"""Reconcile the exact zero-critical candidate's remaining findings and prior isolated mount evidence."""
import json,re,sys
from pathlib import Path
from collect_release_dossier import inventory,require
from review_patched_image_findings import main
root,guest,out=map(Path,sys.argv[1:])
bound=inventory(root)
inventory(guest)
required=("runtime-image/summary.json","runtime-image/trivy.json","runtime-image/grype.json","runtime-image/syft.json","runtime-image/image-id.txt","combined-image-id.txt")
require(all(k in bound for k in required),"Incomplete scanner evidence")
summary=json.loads((root/"runtime-image/summary.json").read_text())
image=(root/"combined-image-id.txt").read_text().strip()
require(re.fullmatch(r"sha256:[a-f0-9]{64}",image) and image==(root/"runtime-image/image-id.txt").read_text().strip(),"Image identity mismatch")
require(image=="sha256:0ae8beb6d950511026f136034e12359c817fe1ae2018a334fb5ca08fee859db6","Unexpected image")
require(summary["severe_counts"]=={"trivy":{"critical":0,"high":65},"grype":{"critical":0,"high":64}},"Unexpected scanner counts")
require(summary["secret_count"]==0 and summary["image_security_gate"] is False,"Unexpected scope")
main(root,out,source_run=49868286962,source_artifact=17035574277,guest_path=guest)
report=json.loads(out.read_text())
report.update(image_id=image,source_commit="4ee28d4020c40a83bdc5087284d6bfac6774e7af02f2d2bc36b9982fefaa53a0",guest_source_run=49781329170,guest_source_artifact=16993145061,previous_combined_counts={"trivy":{"critical":1,"high":109},"grype":{"critical":1,"high":108}},same_scanner_database_comparison="NOT_ESTABLISHED",actual_final_image_mount="NOT_RUN",release_authorized=False)
out.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps({"classification":"ZERO_CRITICAL_CANDIDATE_RECONCILIATION","image_id":image,"counts":summary["severe_counts"],"mount_reconciliation":report["mount_reconciliation"],"actual_final_image_mount":"NOT_RUN","release_authorized":False}))
