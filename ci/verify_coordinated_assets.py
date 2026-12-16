"""Verify a coordinated build's actual manifest and bundle bytes, not a deploy approval."""
import hashlib,json,pathlib,sys,urllib.parse
bench,out=map(pathlib.Path,sys.argv[1:])
site=bench/"sites/assets"
manifest=site/"assets.json"
if not manifest.is_file():raise ValueError("Missing actual new asset manifest")
old=json.loads((out/"original-assets.json").read_text())
new=json.loads(manifest.read_text())
required={k for k,v in old.items() if isinstance(v,str) and v.startswith(("/assets/frappe/","/assets/erpnext/"))}
if not required or not required.issubset(new):raise ValueError("Missing publisher bundle names from coordinated build")
rows=[]
for k in sorted(required):
    value=new[k];u=urllib.parse.urlsplit(value)
    if u.scheme or u.netloc or not u.path.startswith(("/assets/frappe/","/assets/erpnext/")):raise ValueError("Unexpected asset location")
    path=(site/u.path.removeprefix("/assets/")).resolve()
    if not path.is_relative_to(bench) or not path.is_file() or path.stat().st_size==0:raise ValueError("Missing actual built asset "+k)
    with path.open("rb") as f:sha=hashlib.file_digest(f,"sha256").hexdigest()
    rows.append({"name":k,"relative_path":u.path,"sha256":sha,"bytes":path.stat().st_size,"changed_manifest_path":old[k]!=value})
if not any(r["changed_manifest_path"] for r in rows):raise ValueError("No new bundle paths; rebuild provenance uncertain")
(out/"new-assets.json").write_bytes(manifest.read_bytes())
report={"classification":"COORDINATED_FRAPPE_ERPNEXT_ASSET_REBUILD","verified_bundles":len(rows),"changed_paths":sum(r["changed_manifest_path"] for r in rows),"bundles":rows,"legacy_exact_css_naming":"FAILED_SEPARATE_GATE","browser_regression":"NOT_RUN","independent_scanners":"NOT_RUN","release_authorized":False}
(out/"coordinated-rebuild.json").write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k!="bundles"},indent=2))
