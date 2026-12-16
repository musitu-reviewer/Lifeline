"""Reconcile latest combined image findings against exact preserved artifact."""
import json,sys
from pathlib import Path
from collect_release_dossier import inventory
from review_patched_image_findings import main
root,out=map(Path,sys.argv[1:])
files=inventory(root)
for name in ("runtime-image/summary.json","runtime-image/trivy.json","runtime-image/syft.json","runtime-image/grype.json"):
    if name not in files:raise ValueError("Missing verified scanner input")
summary=json.loads((root/"runtime-image/summary.json").read_text())
if summary["severe_counts"]!={"trivy":{"critical":4,"high":12},"grype":{"critical":0,"high":11}}:raise ValueError("Unexpected candidate identity")
main(root,out,source_run=49909818636,source_artifact=17052389968)
report=json.loads(out.read_text())
report["previous_combined_counts"]={"trivy":{"critical":0,"high":65},"grype":{"critical":0,"high":64}}
report["observed_count_delta"]={k:{s:report["previous_combined_counts"][k][s]-summary["severe_counts"][k][s] for s in ("critical","high")} for k in summary["severe_counts"]}
report["same_scanner_database_comparison"]="NOT_ESTABLISHED"
# Record the exact scanner target and catalog path rather than infer
# ownership from package names. Do not export raw vulnerability descriptions.
targets=[]
trivy=json.loads((root/"runtime-image/trivy.json").read_text())
syft=json.loads((root/"runtime-image/syft.json").read_text())
for row in trivy["Results"]:
    for v in row.get("Vulnerabilities") or []:
        if v["PkgName"] not in {"setuptools","pdfkit","vite","tmp","@tiptap/core","@vue/server-renderer","lodash","lodash-es","ws"} or v.get("Severity","").upper() not in {"HIGH","CRITICAL"}:continue
        pkgid=v.get("PkgID")
        candidates=[p for p in row.get("Packages") or [] if p.get("Name")==v["PkgName"] and (p.get("ID")==pkgid or p.get("Version")==v.get("InstalledVersion"))]
        targets.append({"name":v["PkgName"],"version":v.get("InstalledVersion"),"target":row.get("Target"),"type":row.get("Type"),"package_paths":[p.get("FilePath") for p in candidates if p.get("FilePath")],"fixed":v.get("FixedVersion")})
catalog=[{"name":a["name"],"version":a["version"],"type":a.get("type"),"paths":[l.get("path") for l in a.get("locations",[]) if l.get("path")]} for a in syft["artifacts"] if a.get("name","").lower() in {"setuptools","pip","pdfkit","vite","tmp","@tiptap/core","@vue/server-renderer","lodash","lodash-es","ws"}]
report["exact_scanner_targets"]=targets
report["catalog_ownership"]=catalog
print(json.dumps({"classification":"EXACT_RESIDUAL_PACKAGE_PATH_REVIEW","targets":targets,"catalog":catalog,"release_authorized":False}))
report["release_authorized"]=False
out.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps({"classification":"LATEST_COMBINED_IMAGE_RECONCILIATION","counts":summary["severe_counts"],"observed_count_delta":report["observed_count_delta"],"same_scanner_database_comparison":"NOT_ESTABLISHED","release_authorized":False}))
