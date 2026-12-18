"""Reconcile authenticated retained baseline metadata; never a production authorization."""
import collections
import hashlib
import json
import pathlib
import sys
from full_runtime_rollback_gate import qualify, require, valid
from collect_release_dossier import inventory

ZERO={"trivy":{"critical":0,"high":0},"grype":{"critical":0,"high":0}}
def reconcile(receipt,accepted,recovered,reimport,licenses):
    app,model=qualify(receipt,accepted,recovered)
    require(receipt.get("remote_archive_readback")=="PASS","Authenticated archive readback missing")
    require(accepted.get("raw_application_severity")==ZERO,"Retained application severe findings differ")
    require(reimport.get("classification")=="SCOPED_B2_FRESH_RUNNER_RUNTIME_REIMPORT_NOT_RELEASE" and reimport.get("release_authorized") is False and [reimport.get("app_image_id"),reimport.get("model_image_id")]==[app,model] and reimport.get("original_images_absent_before_load") is True and all(reimport.get(k)=="PASS" for k in ("exact_reimport","offline_app_smoke","offline_model_payload")),"Independent complete image reimport absent")
    require(licenses.get("classification")=="SCOPED_PAIRED_RUNTIME_LICENSE_INVENTORY_NOT_LEGAL_APPROVAL" and licenses.get("release_authorized") is False and licenses.get("redistribution_approved") is False,"Unexpected license evidence scope")
    register=[]
    for side,image in (("application",app),("model_sidecar",model)):
        r=licenses[side]
        require(r.get("classification")=="SCOPED_SBOM_LICENSE_INVENTORY_NOT_LEGAL_APPROVAL" and r.get("image_id")==image and valid(r.get("source_sbom_sha256")) and r.get("redistribution_approved") is False and r.get("release_authorized") is False,"License inventory not bound to exact image")
        rows=r.get("packages")
        require(isinstance(rows,list) and bool(rows) and len(rows)==r.get("package_records"),"License record count differs")
        for row in rows:
            require(all(isinstance(row.get(k),str) and row[k] for k in ("name","version","ecosystem","review_status")) and isinstance(row.get("declared_licenses"),list) and all(isinstance(x,str) for x in row["declared_licenses"]),"Malformed license row")
            register.append(dict(row,runtime=side,image_id=image,legal_disposition="REVIEW_REQUIRED"))
        require(dict(collections.Counter(x["review_status"] for x in rows))==r.get("review_counts"),"License review counts differ")
    missing=sum(row["review_status"]=="DECLARATION_MISSING_OR_INCOMPLETE" for row in register)
    report={"classification":"INTERNAL_RETAINED_BASELINE_HANDOFF_NOT_RELEASE","source_commit":receipt["source_commit"],"source_run":receipt["source_run"],"app_image_id":app,"model_image_id":model,"snapshot_id":receipt["snapshot_id"],"package_sha256":receipt["package_sha256"],"package_bytes":receipt["package_bytes"],"archive_files":receipt["archive_files"],"retention":"PASS_SCOPED","license_records":len(register),"missing_license_declarations":missing,"license_review_counts":dict(sorted(collections.Counter(row["review_status"] for row in register).items())),"gates":{"exact_baseline_runtime":"PASS_SCOPED_SYNTHETIC","encrypted_offsite_retention":"PASS_SCOPED","independent_image_reimport":"PASS_SCOPED","full_runtime_rollback":"OPEN_PENDING_EXECUTION","isolated_mount":"OPEN_EXACT_IMAGE_HOST_UNVERIFIED","independent_native_financial_recovery":"OPEN_EXACT_PAIR","production_application_admission":"OPEN_SYNTHETIC_ONLY","production_key_custody":"OPEN_OWNER_REQUIRED","redistribution_rights":"OPEN_LEGAL_REVIEW","production_installer":"OPEN_NOT_QUALIFIED","physical_device_acceptance":"OPEN_CUSTOMER_REQUIRED","customer_acceptance":"OPEN_CUSTOMER_REQUIRED","independent_human_release_approval":"OPEN_NOT_ESTABLISHED"},"same_build_production_qualified":False,"release_authorized":False,"redistribution_authorized":False}
    return report,register

def assemble(source,recovery,out):
    source,recovery,out=map(pathlib.Path,(source,recovery,out))
    si,ri=inventory(source),inventory(recovery)
    require(len(si)==460 and len(ri)==6,"Unexpected exact source or recovery evidence inventory")
    def load(root,name):return json.loads((root/name).read_text())
    a=load(source,"runtime-package-rehearsal.json")
    require((source/"runtime-package-rehearsal.json").read_bytes()==(recovery/"runtime-package-rehearsal.json").read_bytes(),"Recovery source acceptance report differs")
    report,register=reconcile(load(recovery,"b2-runtime-retention.json"),a,load(recovery,"authenticated-restore.json"),load(recovery,"runtime-reimport.json"),load(source,"paired-runtime-license-inventory.json"))
    require(report["source_commit"]=="19c495b8e5c788cd81bd2991dad1ff936eab44e827abc60c905df1954e327970" and report["source_run"]=="50294160897" and report["snapshot_id"]=="035dd915006f4226353e7c12726c82b91d0b580233ca77f7365c440f0d4c7dd3" and report["package_sha256"]=="8df4a49ec0153d57b25d9df8a43c23810449e283ae7ba3277c1999cd3aa33142","Not the retained authoritative baseline")
    for side,path in (("application","runtime-image/syft.json"),("model_sidecar","native-tari/model-runtime/syft.json")):
        require(load(source,"paired-runtime-license-inventory.json")[side]["source_sbom_sha256"]==si[path],"License inventory source SBOM differs")
    report.update(source_artifact_id=17232441784,source_artifact_sha256="dcee14d614dd110fbb90f3605097c9eb04b606e78b7cdc810ddd2684a414e63b",recovery_artifact_id=17235915825,recovery_artifact_sha256="e282af2f1cdd88c7bdad50504c57d115b94f973f4f9a50b05d3559e0454f5a6b",verified_source_files=len(si),verified_recovery_files=len(ri))
    out.mkdir(mode=0o700)
    (out/"manifest.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    (out/"license-review-register.json").write_text(json.dumps(register,indent=2,sort_keys=True)+"\n")
    for n in ("runtime-package-rehearsal.json","b2-runtime-retention.json","authenticated-restore.json","runtime-reimport.json"):
        (out/n).write_bytes((recovery/n).read_bytes())
    return report

if __name__=="__main__":
    try:
        require(len(sys.argv)==4,"Expected source evidence, recovery evidence and new output directory")
        print(json.dumps(assemble(*sys.argv[1:]),sort_keys=True))
    except (ValueError,KeyError,OSError,TypeError):
        raise SystemExit("Internal handoff evidence refused")
