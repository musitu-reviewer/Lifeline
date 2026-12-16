"""Inventory exact publisher PDF dependency ownership and native rendering contract."""
import ast,hashlib,importlib.metadata,json,os,pathlib,tomllib
root=pathlib.Path("/home/frappe/frappe-bench/apps")
out=pathlib.Path("pdfkit-contract-evidence");out.mkdir(exist_ok=True)
assert os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863"
package=importlib.metadata.distribution("pdfkit")
rows=[];owners=[]
for app in ("frappe","erpnext"):
    source=root/app/app
    meta=tomllib.loads((root/app/"pyproject.toml").read_text())
    owners.append({"app":app,"requirements":[d for d in meta.get("project",{}).get("dependencies",[]) if "pdfkit" in d.lower()]})
    for p in source.rglob("*.py"):
        if p.is_symlink() or not p.is_file() or p.stat().st_size>2*1024*1024:continue
        try: tree=ast.parse(p.read_text(),filename=str(p))
        except (SyntaxError,UnicodeError):continue
        for node in ast.walk(tree):
            imports=[]
            if isinstance(node,ast.Import):imports=[x.name for x in node.names]
            elif isinstance(node,ast.ImportFrom) and node.module:imports=[node.module]
            elif isinstance(node,ast.Attribute) and isinstance(node.value,ast.Name) and node.value.id=="pdfkit":
                rows.append({"app":app,"path":str(p.relative_to(root/app)),"line":node.lineno,"kind":"PUBLIC_PDFKIT_CALL_OR_REFERENCE","name":node.attr})
            if any(x=="pdfkit" or x.startswith("pdfkit.") for x in imports):
                rows.append({"app":app,"path":str(p.relative_to(root/app)),"line":node.lineno,"kind":"PDFKIT_IMPORT"})
report={"classification":"EXACT_PUBLISHER_PDFKIT_DEPENDENCY_CONTRACT","installed_pdfkit":package.version,"direct_requirements":owners,"source_references":rows,"native_chromium_reference_generation":"VERIFIED_SEPARATELY","pdfkit_removal":"NOT_RUN","release_authorized":False}
(out/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
