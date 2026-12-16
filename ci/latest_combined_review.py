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
if summary["severe_counts"]!={"trivy":{"critical":6,"high":128},"grype":{"critical":6,"high":127}}:raise ValueError("Unexpected candidate identity")
main(root,out,source_run=49799494476,source_artifact=17002018615)
report=json.loads(out.read_text())
report["previous_combined_counts"]={"trivy":{"critical":10,"high":180},"grype":{"critical":13,"high":190}}
report["observed_count_delta"]={k:{s:report["previous_combined_counts"][k][s]-summary["severe_counts"][k][s] for s in ("critical","high")} for k in summary["severe_counts"]}
report["same_scanner_database_comparison"]="NOT_ESTABLISHED"
report["release_authorized"]=False
out.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps({"classification":"LATEST_COMBINED_IMAGE_RECONCILIATION","counts":summary["severe_counts"],"observed_count_delta":report["observed_count_delta"],"same_scanner_database_comparison":"NOT_ESTABLISHED","release_authorized":False}))
