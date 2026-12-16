"""Reconcile exact preserved combined-image scanner metadata; no exclusions."""
import json,sys
from pathlib import Path
from collect_release_dossier import inventory
from review_patched_image_findings import main
root,out=map(Path,sys.argv[1:])
files=inventory(root)
for name in ('runtime-image/summary.json','runtime-image/trivy.json','runtime-image/syft.json','runtime-image/grype.json'):
    if name not in files:raise ValueError('Missing verified scanner input')
summary=json.loads((root/'runtime-image/summary.json').read_text())
if summary['severe_counts']!={'trivy':{'critical':10,'high':180},'grype':{'critical':13,'high':190}}:raise ValueError('Unexpected combined baseline')
main(root,out,source_run=49792819758,source_artifact=16996479327)

# Locate the remaining Python distributions and binary-owning package metadata.
# Only package identities and image-relative scanner targets are emitted.
t=json.loads((root/'runtime-image/trivy.json').read_text())
s=json.loads((root/'runtime-image/syft.json').read_text())
selected={"pdfkit","setuptools","pebble"}
owners=[]
for item in t["Results"]:
    for v in item.get("Vulnerabilities") or []:
        if v.get("PkgName") not in selected or v.get("Severity","").upper() not in {"HIGH","CRITICAL"}:continue
        target=item.get("Target","")
        if isinstance(target,str) and len(target)<=512:
            owners.append({"scanner":"trivy","package":v["PkgName"],"version":v.get("InstalledVersion"),"target":target})
for a in s["artifacts"]:
    if a.get("name") not in selected:continue
    owners.append({"scanner":"syft","package":a["name"],"version":a["version"],"ecosystem":a["type"],"paths":[x.get("path","") for x in a.get("locations",[]) if isinstance(x,dict) and isinstance(x.get("path"),str)][:8]})
dpkg=(root/"runtime-image/dpkg.tsv").read_text().splitlines()
pebble=[line for line in dpkg if line.split("\t",1)[0].split(":",1)[0]=="pebble"]
report=json.loads(out.read_text())
report["residual_package_owners"]=owners;report["pebble_dpkg_rows"]=pebble
out.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps({"residual_package_owners":owners,"pebble_dpkg_rows":pebble}))

# Distinguish real installed distributions from package metadata discovered in
# embedded archives; retain both as open until provenance is reconciled.
detail=[]
for item in t["Results"]:
    for p in item.get("Packages") or []:
        if p.get("Name") not in {"setuptools","pdfkit"}:continue
        allowed={k:p[k] for k in ("Name","Version","FilePath","PkgPath","Locations","ID","Identifier") if k in p}
        detail.append(allowed)
report=json.loads(out.read_text());report["python_package_locations"]=detail
out.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps({"python_package_locations":detail}))
