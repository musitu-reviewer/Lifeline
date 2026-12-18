"""Reconcile full-runtime transition evidence, not an execution or release oracle.

Inputs must independently originate from authenticated recovery and actual
disposable native jobs. This module cannot establish evidence provenance.
"""
import json
import pathlib
import re
import sys

HASH=re.compile(r"[0-9a-f]{64}")
IMAGE=re.compile(r"sha256:[0-9a-f]{64}")
SCENARIOS={"success":0,"failed-post-migration":86,"interrupted-post-migration":143}
PASS_FIELDS=("archive_integrity","archive_config_and_layer_identity","same_daemon_reimport",
             "fresh_synthetic_native_installation","reimport_database_restore",
             "reimport_attachment_restore","reimport_browser","reimport_banking",
             "reimport_financial_print","reimport_scheduler_lifecycle","reimport_flow_daemon",
             "reimport_tari_gateway","model_payload_readback","model_offline_inference","offline_nonroot_smoke")
SCOPED_FIELDS=("reimport_flow_local_sessions","reimport_native_flow_site","reimport_tari_speech")

def require(ok,msg):
    if not ok:raise ValueError(msg)

def valid(value,pattern=HASH):
    return isinstance(value,str) and pattern.fullmatch(value) is not None

def count(value,n):
    return type(value) is int and value==n

def qualify(receipt,accepted,recovered,*,allow_local=False):
    require(all(isinstance(x,dict) and x.get("release_authorized") is False for x in (receipt,accepted,recovered)),"Unadmitted evidence scope")
    local=receipt.get("classification")=="SCOPED_ENCRYPTED_RUNTIME_PAIR_RETENTION_NOT_RELEASE"
    if local:
        require(allow_local and receipt.get("encrypted_snapshot_readback")==receipt.get("restored_archive_bytes")=="PASS" and receipt.get("permanent_offsite_retention")=="NOT_ESTABLISHED","Local encrypted rehearsal target required")
    else:
        require(receipt.get("classification")=="SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_NOT_RELEASE" and receipt.get("encrypted_backup")=="PASS","Retained image pair required")
    require(all(valid(receipt.get(k)) for k in ("source_commit","snapshot_id","package_sha256")) and type(receipt.get("package_bytes")) is int and receipt["package_bytes"]>0 and isinstance(receipt.get("source_run"),str) and re.fullmatch("[1-9][0-9]*",receipt["source_run"]),"Invalid retention identity")
    images=[receipt.get(k) for k in ("app_image_id","model_image_id")]
    require(all(valid(x,IMAGE) for x in images) and images[0]!=images[1],"Invalid complete image pair")
    require(accepted.get("classification")=="SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE" and accepted.get("source_commit")==receipt["source_commit"] and [accepted.get("image_id"),accepted.get("model_image_id")]==images,"Acceptance not bound to pair")
    require(all(accepted.get(k)=="PASS" for k in PASS_FIELDS) and all(accepted.get(k)=="PASS_SCOPED_EXACT_PAIR" for k in SCOPED_FIELDS) and accepted.get("original_image_registration_absent_before_load") is True and count(accepted.get("reimport_financial_requests"),400),"Incomplete original runtime qualification")
    archives=receipt.get("archive_files")
    require(isinstance(archives,dict) and set(archives)=={"runtime-image.tar.gz","tari-image.tar.gz"},"Incomplete archive inventory")
    total=0
    for name,prefix in (("runtime-image.tar.gz","archive"),("tari-image.tar.gz","model_archive")):
        row=archives[name]
        require(isinstance(row,dict) and valid(row.get("sha256")) and type(row.get("bytes")) is int and row["bytes"]>0 and row["sha256"]==accepted.get(prefix+"_sha256") and row["bytes"]==accepted.get(prefix+"_bytes"),"Archive acceptance identity differs")
        total+=row["bytes"]
    require(receipt["package_bytes"]>=total,"Package cannot contain admitted archives")
    require(all(recovered.get(k)==receipt[k] for k in ("snapshot_id","package_sha256","package_bytes","app_image_id","model_image_id")),"Recovered archive identity differs")
    if local:
        require(recovered.get("classification")=="SCOPED_RETAINED_RUNTIME_PAIR_RECOVERY_NOT_RELEASE" and recovered.get("restored_archive_bytes")=="PASS" and recovered.get("independent_host")=="NOT_ESTABLISHED","Local authenticated archive readback absent")
    else:
        require(recovered.get("classification")=="SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_RESTORED_NOT_RELEASE" and recovered.get("archive_identity")=="PASS" and recovered.get("source_inputs_required") is False,"Independent authenticated archive readback absent")
    return tuple(images)

def verify(prior,prior_acceptance,prior_recovery,target,target_acceptance,target_recovery,scenarios):
    p=qualify(prior,prior_acceptance,prior_recovery)
    t=qualify(target,target_acceptance,target_recovery,allow_local=True)
    require(p[0]!=t[0] and prior["source_commit"]!=target["source_commit"] and prior["snapshot_id"]!=target["snapshot_id"] and prior["package_sha256"]!=target["package_sha256"],"Distinct admitted application runtime revisions required")
    require(isinstance(scenarios,list) and len(scenarios)==3 and all(isinstance(r,dict) for r in scenarios),"Three runtime transition scenarios required")
    require({r.get("scenario") for r in scenarios}==set(SCENARIOS),"Scenario inventory differs")
    used=set()
    for row in scenarios:
        code=SCENARIOS[row["scenario"]]
        require(row.get("classification")=="SCOPED_NATIVE_FULL_RUNTIME_TRANSITION_NOT_RELEASE" and row.get("release_authorized") is False and row.get("prior_snapshot_id")==prior["snapshot_id"] and row.get("target_snapshot_id")==target["snapshot_id"] and row.get("prior_package_sha256")==prior["package_sha256"] and row.get("target_package_sha256")==target["package_sha256"],"Transition evidence not bound to admitted archives")
        require(row.get("migration")=="PASS" and count(row.get("upgrade_exit"),code) and row.get("controlled_failure") is (code==86) and row.get("interrupted") is (code==143),"Incorrect actual migration or failure outcome")
        require(count(row.get("interrupted_worker_exit"),143) if code==143 else row.get("interrupted_worker_exit") is None,"Interrupted worker exit not verified")
        backup=row.get("encrypted_pre_upgrade_backup_sha256")
        require(valid(backup) and row.get("target_restored_backup_sha256")==row.get("rollback_restored_backup_sha256")==backup and row.get("rollback_fresh_schema") is True and row.get("target_fresh_schema") is True and row.get("source_preserved_offline") is True,"Pre-upgrade backup restoration differs")
        phases=row.get("phases")
        require(isinstance(phases,dict) and set(phases)=={"prior","target","rollback"},"Incomplete native transition stages")
        ledger=phases["prior"].get("native_ledger_sha256")
        attachments=phases["prior"].get("attachment_manifest_sha256")
        require(valid(ledger) and valid(attachments),"Original native oracle absent")
        for name,images in (("prior",p),("target",t),("rollback",p)):
            stage=phases[name]
            require(isinstance(stage,dict) and [stage.get("app_image_id"),stage.get("model_image_id")]==list(images) and stage.get("release_authorized") is False,"Runtime stage image differs")
            for key in ("app_container_id","model_container_id"):
                cid=stage.get(key)
                require(valid(cid) and cid not in used,"Fresh distinct container identity required")
                used.add(cid)
            require(stage.get("network")=="none" and stage.get("runtime_packages_reinstalled") is False and stage.get("model_inference")=="PASS","Complete offline runtime execution absent")
            require(stage.get("native_ledger_sha256")==ledger and stage.get("attachment_manifest_sha256")==attachments and count(stage.get("identical_replays"),100) and count(stage.get("duplicate_records"),0) and stage.get("shift_difference_minor")=="0","Native financial or attachment reconciliation differs")
    return {"classification":"SCOPED_FULL_RUNTIME_ROLLBACK_EVIDENCE_CONSISTENCY_NOT_RELEASE",
            "full_runtime_rollback":"PASS_SCOPED","scenarios":3,"financial_replays":900,
            "prior_app_image_id":p[0],"target_app_image_id":t[0],"model_changed":p[1]!=t[1],
            "evidence_provenance":"REQUIRES_INDEPENDENT_VERIFICATION",
            "target_custody":"LOCAL_ENCRYPTED_REHEARSAL_ONLY" if target["classification"]=="SCOPED_ENCRYPTED_RUNTIME_PAIR_RETENTION_NOT_RELEASE" else "ENCRYPTED_B2",
            "physical_host":"NOT_ESTABLISHED","release_authorized":False}

if __name__=="__main__":
    if len(sys.argv)!=8:raise SystemExit("Supply prior receipt, acceptance, recovery; target receipt, acceptance, recovery; and scenario list")
    try:
        args=[]
        for path in map(pathlib.Path,sys.argv[1:]):
            require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=4*1024*1024,"Invalid evidence file")
            args.append(json.loads(path.read_text()))
        print(json.dumps(verify(*args),sort_keys=True))
    except (ValueError,KeyError,TypeError,AttributeError,OSError):
        raise SystemExit("Full runtime rollback evidence rejected")
