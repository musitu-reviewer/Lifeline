"""Actual native synthetic invoice, payment and receipt renderer parity."""
import argparse,hashlib,json,os,pathlib,re,sys,urllib.parse
SITE="lifeline-v4.test"
COMPANY="LIFELINE SYNTHETIC"
def require(v,m):
    if not v:raise ValueError(m)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def guard(a):
    require(os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863","Authorized CI only")
    require(a.bench.resolve()==pathlib.Path("/home/frappe/frappe-bench") and a.work.name=="pdf" and a.work.parent.name.startswith("lifeline-native."),"Disposable fixture only")
    cfg=json.loads((a.bench/"sites"/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Local synthetic site required")
def extract(a):
    import frappe
    from frappe.utils.pdf import prepare_options
    frappe.init(site=SITE,sites_path=str(a.bench/"sites"));frappe.connect();frappe.set_user("Administrator")
    try:
        from lifeline_hospitality import api
        api._gate()
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Synthetic company only")
        state=json.loads(a.state.read_text())
        inv=state["invoice"]["invoice_id"];payment=state["payment"]["payment_id"]
        rows=[("invoice","Sales Invoice",inv,"Standard"),("payment","Payment Entry",payment,"Standard"),("receipt","Payment Entry",payment,"LIFELINE Synthetic Cash Receipt")]
        manifest=[]
        for label,doctype,name,fmt in rows:
            doc=frappe.get_doc(doctype,name)
            require(doc.company==COMPANY and doc.docstatus==1,"Submitted native voucher required")
            # Same native document and print format; no hand-authored reference.
            html=frappe.get_print(doctype,name,print_format=fmt,as_pdf=False,no_letterhead=1)
            require(isinstance(html,str) and 0<len(html)<=4*1024*1024,"Bounded actual native HTML required")
            native=frappe.get_print(doctype,name,print_format=fmt,as_pdf=True,no_letterhead=1)
            require(isinstance(native,bytes) and native.startswith(b"%PDF"),"Actual native reference PDF required")
            _,options=prepare_options(html,{})
            html_path=a.work/(label+".html");html_path.write_text(html)
            pdf_path=a.work/(label+"-reference.pdf");pdf_path.write_bytes(native)
            allowed={}
            for key in ("page-size","page-width","page-height","margin-top","margin-bottom","margin-left","margin-right","orientation"):
                if key in options:allowed[key]=options[key]
            required=[name,"15.00"]
            if label=="receipt":required.extend(["NOT FISCAL","TEST OUTPUT ONLY"])
            manifest.append({"label":label,"doctype":doctype,"print_format":fmt,"required":required,"native_options":allowed,"html_sha256":sha(html_path),"reference_sha256":sha(pdf_path)})
        (a.work/"manifest.json").write_text(json.dumps(manifest,indent=2))
        print(json.dumps({"classification":"NATIVE_PDF_REFERENCE_GENERATION","documents":len(manifest),"release_authorized":False}))
    finally:frappe.db.rollback();frappe.destroy()
def render(a):
    from weasyprint import HTML,CSS,default_url_fetcher
    assets=(a.bench/"sites"/"assets").resolve()
    apps=(a.bench/"apps").resolve()
    def fetch(url):
        p=urllib.parse.urlsplit(url)
        if p.scheme=="data" and len(url)<=4*1024*1024:return default_url_fetcher(url)
        if p.scheme=="file":
            path=pathlib.Path(urllib.parse.unquote(p.path)).resolve()
        elif p.scheme in ("http","https") and p.hostname in (SITE,"127.0.0.1","localhost") and p.path.startswith("/assets/"):
            path=(assets/p.path.removeprefix("/assets/")).resolve()
        else:raise ValueError("Nonlocal asset denied")
        if not(path.is_relative_to(assets) or path.is_relative_to(apps)) or not path.is_file() or path.stat().st_size>16*1024*1024:raise ValueError("Asset outside approved publisher paths")
        return default_url_fetcher(path.as_uri())
    for row in json.loads((a.work/"manifest.json").read_text()):
        label=row["label"];path=a.work/(label+".html")
        require(sha(path)==row["html_sha256"],"Native HTML changed")
        opt=row["native_options"];size=opt.get("page-size","A4")
        if opt.get("page-width") or opt.get("page-height"):
            width,height=opt.get("page-width"),opt.get("page-height")
            require(isinstance(width,str) and isinstance(height,str) and all(re.fullmatch(r"[0-9.]+(?:mm|cm|in|pt)",x) for x in (width,height)),"Unsupported custom native paper size")
            size=width+" "+height
        else:
            require(isinstance(size,str) and re.fullmatch(r"(?:A[0-9]|Letter|Legal|Tabloid)",size,re.I),"Unsupported native paper size")
            if str(opt.get("orientation","")).lower()=="landscape":size+=" landscape"
        decl=["size: "+size]
        for side in ("top","bottom","left","right"):
            val=opt.get("margin-"+side)
            if val is not None:
                require(isinstance(val,str) and re.fullmatch(r"[0-9.]+(?:mm|cm|in|pt)",val),"Unsupported native margin")
                decl.append("margin-"+side+": "+val)
        style="@page { "+"; ".join(decl)+"; }"
        HTML(string=path.read_text(),base_url="https://"+SITE+"/",url_fetcher=fetch).write_pdf(str(a.work/(label+"-candidate.pdf")),stylesheets=[CSS(string=style)])
def compare(a):
    from verify_financial_pdf import extract,compare
    rows=[]
    for item in json.loads((a.work/"manifest.json").read_text()):
        label=item["label"];ref=a.work/(label+"-reference.pdf")
        require(sha(ref)==item["reference_sha256"],"Reference bytes changed")
        r=compare(extract(ref),extract(a.work/(label+"-candidate.pdf")),item["required"])
        rows.append({"document":label,"result":r})
    report={"classification":"ACTUAL_NATIVE_FINANCIAL_PDF_PARITY","documents":rows,"all_pass":all(r["result"]["pass"] for r in rows),"release_authorized":False,"visual_inspection":"NOT_RUN"}
    print(json.dumps(report,indent=2));raise SystemExit(0 if report["all_pass"] else 1)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("extract","render","compare"));p.add_argument("--bench",type=pathlib.Path,required=True);p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--state",type=pathlib.Path,required=True);a=p.parse_args();guard(a);globals()[a.phase](a)
