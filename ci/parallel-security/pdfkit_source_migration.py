"""Versioned source-derived offline financial renderer for a scoped qualification."""
import argparse,ast,hashlib,json,os,tomllib
from pathlib import Path

VERSION="16.65.0+lifeline.pdf2"
PAYMENT_CSS='@media print { .section-break:has([data-fieldname="remarks"]) { break-before: page !important; page-break-before: always !important; } }'
def require(v,m):
    if not v:raise ValueError(m)
def once(s,a,b):
    require(s.count(a)==1,"Publisher source anchor differs")
    return s.replace(a,b,1)
def function(s,name,replacement):
    nodes=[n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name==name]
    require(len(nodes)==1,"Unexpected publisher function: "+name)
    n=nodes[0];lines=s.splitlines(keepends=True)
    start=min([n.lineno]+[x.lineno for x in n.decorator_list])-1
    return "".join(lines[:start])+replacement.rstrip()+"\n"+"".join(lines[n.end_lineno:])
def pdf(s):
    s=once(s,'import pdfkit\nimport pdfkit.api\nfrom pdfkit.pdfkit import PDFKit as OriginalPDFKit\n\npdfkit.source.unicode = str  # NOTE: upstream bug; PYTHONOPTIMIZE=1 optimized this away\n','')
    a=s.index("PDF_CONTENT_ERRORS = [");b=s.index("def pdf_header_html(",a)
    require("class FrappePDFKit(OriginalPDFKit):" in s[a:b] and "pdfkit.api.PDFKit = FrappePDFKit" in s[a:b],"Unexpected legacy renderer declarations")
    s=s[:a]+s[b:]
    s=function(s,"get_pdf",'''def get_pdf(html, options=None, output: PdfWriter | None = None, smart_shrinking: bool = False):
    """Render authorized HTML through the qualified offline renderer."""
    from pypdf import PdfReader
    if output is not None and (options or {}).get("password"):
        frappe.throw(_("Encrypted writer append is not supported"))
    result = get_plutoprint_pdf(None, html, options, None, pdf_generator="PlutoPrint")
    if output is not None:
        output.append_pages_from_reader(PdfReader(io.BytesIO(result), strict=True))
        return output
    return result''')
    s=function(s,"get_chrome_pdf",'''def get_chrome_pdf(print_format, html, options, output, pdf_generator=None):
    if pdf_generator != "chrome":
        return None
    frappe.throw(_("Chromium PDF rendering is not qualified for this runtime"))''')
    s=function(s,"get_plutoprint_pdf",'''def get_plutoprint_pdf(print_format, html, options, output, pdf_generator=None):
    from frappe.utils.pdf_generator.pdf_merge import PDFTransformer
    from frappe.utils.pdf_generator.pluto import PlutoBrowser, plutoprint_can_render
    from bs4 import BeautifulSoup

    if pdf_generator != "PlutoPrint":
        return None
    opts = dict(options or {})
    if opts.get("page-ranges") or not plutoprint_can_render(html):
        frappe.throw(_("This print format requires an unqualified PDF renderer"))
    supported = {"page-size", "page-width", "page-height", "orientation",
                 "margin-top", "margin-bottom", "margin-left", "margin-right",
                 "header-spacing", "header-includes-top-margin", "fit-height", "scale", "password",
                 "block-external-requests", "page-ranges", "encoding",
                 "print-media-type", "background", "images", "quiet",
                 "disable-javascript", "disable-local-file-access",
                 "disable-smart-shrinking"}
    if set(opts) - supported:
        frappe.throw(_("Unsupported PDF rendering options"))
    opts["block-external-requests"] = True
    if not any(opts.get(k) for k in ("page-size", "page-height", "page-width")):
        paper = frappe.db.get_single_value("Print Settings", "pdf_page_size") or "A4"
        if paper == "Custom":
            opts["page-height"] = frappe.db.get_single_value("Print Settings", "pdf_page_height")
            opts["page-width"] = frappe.db.get_single_value("Print Settings", "pdf_page_width")
        else:
            opts["page-size"] = paper
    for side in ("left", "right"):
        opts.setdefault("margin-" + side, "15mm")
    soup = BeautifulSoup(html, "html5lib")
    for side, element in (("top", "header-html"), ("bottom", "footer-html")):
        if not soup.find(id=element):
            opts.setdefault("margin-" + side, "15mm")
    return PDFTransformer(PlutoBrowser(print_format, html, opts)).transform_pdf(output=output)''')
    ast.parse(s);return s
def print_utils(s):
    anchor='\tsettings = settings or local.form_dict.get("settings")'
    s=once(s,anchor,'\tif as_pdf:\n\t\trequested = local.form_dict.get("pdf_generator") or pdf_generator\n\t\tif requested == "chrome":\n\t\t\tfrappe.throw("Chromium PDF rendering is not qualified for this runtime")\n\t\tif generator == "wkhtmltopdf" or (generator == "chrome" and uses_beta_renderer(pf_doc)):\n\t\t\tgenerator = "PlutoPrint"\n\t\tif generator != "PlutoPrint":\n\t\t\tfrappe.throw("This PDF renderer is not qualified for this runtime")\n\n'+anchor)
    anchor='\t\thtml = str(response.data, "utf-8")'
    extra='\n\t\tif as_pdf and doctype == "Payment Entry" and pf_doc is None and not style:\n\t\t\tif html.count("</head>") != 1:\n\t\t\t\tfrappe.throw("Native payment print layout is not recognized")\n\t\t\thtml = html.replace("</head>", '+repr("<style>"+PAYMENT_CSS+"</style></head>")+', 1)'
    s=once(s,anchor,anchor+extra)
    ast.parse(s);return s
def builder(s):
    # Native attachment generation can go directly through the builder rather
    # than get_print. Preserve the actual layout and permissions; select the
    # offline renderer only for compatible HTML and reject all other engines.
    old='\t\tgenerator_name = pf.get("pdf_generator") or "chrome"\n\t\tif generator_name == "PlutoPrint":\n\t\t\tfrom frappe.utils.print_utils import resolve_pdf_generator\n\n\t\t\tgenerator_name = resolve_pdf_generator(pf)'
    new='\t\tfrom frappe.utils.pdf_generator.pluto import plutoprint_blockers\n\t\tgenerator_name = pf.get("pdf_generator") or "PlutoPrint"\n\t\tif generator_name in ("chrome", "wkhtmltopdf"):\n\t\t\tgenerator_name = "PlutoPrint"\n\t\tif generator_name != "PlutoPrint" or plutoprint_blockers(pf):\n\t\t\tfrappe.throw(_("This builder PDF format requires an unqualified renderer"))'
    s=once(s,old,new);ast.parse(s);return s
def imports_pdfkit(s):
    return any((isinstance(n,ast.Import) and any(x.name.split(".")[0]=="pdfkit" for x in n.names)) or (isinstance(n,ast.ImportFrom) and (n.module or "").split(".")[0]=="pdfkit") for n in ast.walk(ast.parse(s)))
def main():
    p=argparse.ArgumentParser();p.add_argument("--bench",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    ctx={"GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":"musitu-reviewer/Lifeline","GITHUB_REPOSITORY_ID":"1498891738","GITHUB_WORKFLOW":"Hospitality V4 native PDFKit removal qualification","GITHUB_JOB":"native_erpnext_baseline","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_REF":"refs/heads/integration/hospitality-v4-github-20261216"}
    require(all(os.environ.get(k)==v for k,v in ctx.items()),"Exact disposable qualification required")
    require(a.bench.resolve()==Path("/home/frappe/frappe-bench") and not (a.bench/"sites/lifeline-v4.test").exists(),"Fresh pinned publisher required")
    root=a.bench/"apps/frappe";require(root.resolve()==root and root.is_dir(),"Unexpected source root")
    transforms={"frappe/utils/pdf.py":pdf,"frappe/utils/print_utils.py":print_utils,\n                "frappe/utils/print_format_generator.py":builder,
                "pyproject.toml":lambda s:once(s,'    "pdfkit~=1.0.0",\n',''),
                "frappe/__init__.py":lambda s:once(s,'__version__ = "16.65.0"','__version__ = "'+VERSION+'"')}
    original={};derived={};changes={}
    for name,fn in transforms.items():
        path=root/name;require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root),"Invalid source path")
        original[name]=path.read_text(encoding="utf-8");derived[name]=fn(original[name])
        changes[name]={"before_sha256":hashlib.sha256(original[name].encode()).hexdigest(),"after_sha256":hashlib.sha256(derived[name].encode()).hexdigest()}
    before=tomllib.loads(original["pyproject.toml"])["project"]["dependencies"]
    after=tomllib.loads(derived["pyproject.toml"])["project"]["dependencies"]
    require(before.count("pdfkit~=1.0.0")==1 and after==[x for x in before if x!="pdfkit~=1.0.0"],"Unrelated dependency change")
    checked=0;other=[];tests=[]
    for app in ("frappe","erpnext"):
        source=a.bench/"apps"/app/app;require(source.is_dir(),"Missing source root")
        for path in sorted(source.rglob("*.py")):
            if path.is_symlink() or not path.resolve().is_relative_to(source.resolve()):continue
            checked+=1
            if not imports_pdfkit(path.read_text(encoding="utf-8")):continue
            relative=path.relative_to(source)
            if app=="frappe" and relative.as_posix()=="utils/pdf.py":continue
            (tests if path.name.startswith("test_") or "tests" in relative.parts else other).append(app+"/"+relative.as_posix())
    a.out.mkdir(parents=True,exist_ok=True)
    report={"classification":"SCOPED_SOURCE_DERIVED_PDFKIT_REMOVAL_CANDIDATE","upstream_version":"16.65.0","derived_version":VERSION,"changes":changes,"source_python_files_checked":checked,"other_runtime_imports":other,"test_only_imports":tests,"native_acceptance":"NOT_RUN","release_authorized":False}
    (a.out/"pdfkit-source-migration.json").write_text(json.dumps(report,indent=2)+"\n")
    require(not other,"Additional native runtime PDFKit consumers require migration")
    for name,s in derived.items():
        path=root/name;require(path.read_text(encoding="utf-8")==original[name],"Source changed during derivation");path.write_text(s,encoding="utf-8")
    require(not imports_pdfkit((root/"frappe/utils/pdf.py").read_text()),"Legacy import remains")
    print(json.dumps(report))
if __name__=="__main__":main()
