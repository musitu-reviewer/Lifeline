"""Exact pair evidence consistency gate; does not execute or authorize recovery."""
import json,re,sys,pathlib
from full_runtime_rollback_gate import require,valid,IMAGE

def reconcile(receipt,summary,source,recipient):
    require(all(isinstance(x,dict) and x.get("release_authorized") is False for x in (receipt,summary,source,recipient)),"Unadmitted evidence scope")
    require(valid(receipt.get("app_image_id"),IMAGE) and valid(receipt.get("model_image_id"),IMAGE) and receipt["app_image_id"]!=receipt["model_image_id"] and all(valid(receipt.get(k)) for k in ("snapshot_id","package_sha256")),"Invalid retained pair identity")
    require(summary.get("classification")=="SCOPED_SEPARATE_HOSTED_RUNNER_DATABASE_RESTORE" and summary.get("native_financial_readback")==summary.get("synthetic_attachment_tree_restore")=="PASS" and summary.get("separate_runner_fingerprints") is True and summary.get("recipient_key_transfer") is False and summary.get("destination_replays")==100 and summary.get("duplicates")==0,"Independent native database evidence absent")
    for role,phase in (("source",source),("recipient",recipient)):
        require(phase.get("classification")=="SCOPED_EXACT_PAIR_CROSS_RUNNER_PHASE" and phase.get("role")==role and type(phase.get("job_id")) is int and phase["job_id"]>0 and phase["job_id"]==summary.get(role+"_job"),"Exact actual job evidence absent")
        require(all(phase.get(k)==receipt[k] for k in ("app_image_id","model_image_id","snapshot_id","package_sha256")),"Retained pair differs")
        require(phase.get("archive_identity")==phase.get("model_inference")=="PASS" and phase.get("original_images_absent_before_load") is True and phase.get("runtime_packages_reinstalled") is False and phase.get("network")=="none","Exact offline runtime execution absent")
        require(all(valid(phase.get(k)) for k in ("runner_fingerprint","app_container_id","model_container_id")),"Invalid runner/container identity")
    require(source["job_id"]!=recipient["job_id"] and source["runner_fingerprint"]!=recipient["runner_fingerprint"] and len({p[k] for p in (source,recipient) for k in ("app_container_id","model_container_id")})==4,"Independent runners and containers required")
    return {"classification":"SCOPED_EXACT_PAIR_INDEPENDENT_NATIVE_RECOVERY_NOT_RELEASE","independent_exact_runtime_financial_recovery":"PASS_SCOPED","app_image_id":receipt["app_image_id"],"model_image_id":receipt["model_image_id"],"snapshot_id":receipt["snapshot_id"],"package_sha256":receipt["package_sha256"],"source_job":source["job_id"],"recipient_job":recipient["job_id"],"native_financial_readback":"PASS","attachment_readback":"PASS","offline_model_inference":"PASS","destination_replays":100,"duplicates":0,"physical_host":"NOT_ESTABLISHED","production_key_custody":"NOT_RUN","evidence_provenance":"REQUIRES_INDEPENDENT_VERIFICATION","release_authorized":False}
if __name__=="__main__":
    print(json.dumps(reconcile(*(json.loads(pathlib.Path(p).read_text()) for p in sys.argv[1:])),sort_keys=True))
