"""Discover actual Python PDFKit API use and candidate renderer dependencies."""
import ast,importlib.metadata as md,importlib.util,json,pathlib,sys
roots={}
for name in ("frappe","erpnext"):
    spec=importlib.util.find_spec(name)
    if spec is None or not spec.origin:raise ValueError("Missing recovered app")
    roots[name]=pathlib.Path(spec.origin).parent
rows=[];count=0;parse_errors=[]
for app,root in roots.items():
    for p in sorted(root.rglob("*.py")):
        if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):continue
        count+=1
        try:tree=ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError,UnicodeError):parse_errors.append(app+"/"+str(p.relative_to(root)));continue
        aliases=set()
        for n in ast.walk(tree):
            if isinstance(n,ast.Import):
                aliases.update(x.asname or x.name for x in n.names if x.name=="pdfkit")
            if isinstance(n,ast.ImportFrom) and (n.module or "").split(".")[0]=="pdfkit":
                rows.append({"app":app,"file":str(p.relative_to(root)),"line":n.lineno,"api":"from "+str(n.module),"names":[x.name for x in n.names]})
        for n in ast.walk(tree):
            if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id in aliases:
                rows.append({"app":app,"file":str(p.relative_to(root)),"line":n.lineno,"api":n.attr})
            if isinstance(n,ast.Import):
                for x in n.names:
                    if x.name=="pdfkit":rows.append({"app":app,"file":str(p.relative_to(root)),"line":n.lineno,"api":"import pdfkit"})
versions={}
for name in ("pdfkit","weasyprint","playwright","pypdf","frappe","erpnext","setuptools"):
    try:versions[name]=md.version(name)
    except md.PackageNotFoundError:versions[name]=None
report={"classification":"SCOPED_PDFKIT_CONSUMER_MIGRATION_REVIEW","files_checked":count,"parse_errors":parse_errors,"pdfkit_calls":rows,"renderer_distribution_versions":versions,"native_replacement":"NOT_RUN","release_authorized":False}
print(json.dumps(report))
if parse_errors:raise SystemExit("Source review incomplete")
if not rows:raise SystemExit("No consumer found; verify source roots")
