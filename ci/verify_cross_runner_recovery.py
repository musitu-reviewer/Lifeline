"""Independent cross-runner evidence reconciliation. Not physical-host acceptance."""
import json,os,re,subprocess,sys
from pathlib import Path
from collect_release_dossier import inventory

def require(v,m):
    if not v:raise ValueError(m)
def report(root,file,classification):
    x=json.loads((root/file).read_text())
    require(x.get("classification")==classification and x.get("release_authorized") is False,"Unexpected recovery report")
    return x
def summarize(root,run,attempt,commit):
    roots={k:root/k for k in ("source","recipient")}
    hashes={k:inventory(p) for k,p in roots.items()}
    for role,p in roots.items():
        c=report(p,"context.json","CROSS_RUNNER_RECOVERY_CONTEXT")
        require(c["run"]==run and c["attempt"]==attempt and c["commit"]==commit and c["role"]==role,"Cross-runner evidence context mismatch")
    s=report(roots["source"],"source-transfer.json","SYNTHETIC_ENCRYPTED_CROSS_RUNNER_TRANSFER")
    r=report(roots["recipient"],"recipient-restore.json","SYNTHETIC_CROSS_RUNNER_RESTORED_DATABASE")
    require(re.fullmatch(r"[0-9a-f]{64}",s["ciphertext_sha256"]) and s["ciphertext_sha256"]==r["ciphertext_sha256"],"Ciphertext identity mismatch")
    require(s["private_key_uploaded"] is False and s["plaintext_sql_uploaded"] is False and r["recipient_private_key_transferred"] is False and r["fresh_schema"] is True and r["distinct_runner_fingerprints"] is True and r["physical_separate_host"]=="NOT_ESTABLISHED","Recovery scope mismatch")
    require(s["source_runner"]==r["source_runner"] and s["recipient_runner"]==r["recipient_runner"] and s["source_runner"]!=s["recipient_runner"],"Runner fingerprint mismatch")
    require(s["plaintext_attachments_uploaded"] is False and s["site_file_count"]==r["site_file_count"]>=2 and
            s["site_file_manifest_sha256"]==r["site_file_manifest_sha256"] and r["attachment_bytes"]=="PASS","Attachment byte reconciliation failed")
    sa=report(roots["source"],"source-attachments.json","SCOPED_NATIVE_RECOVERY_ATTACHMENTS")
    ra=report(roots["recipient"],"recipient-attachments.json","SCOPED_NATIVE_RECOVERY_ATTACHMENTS")
    require(sa["phase"]=="seed" and ra["phase"]=="verify" and sa["native_binding"]==ra["native_binding"]=="PASS" and
            sa["attachments"]==ra["attachments"] and len(sa["attachments"])==2 and {x["private"] for x in sa["attachments"]}=={True,False},"Native File binding not recovered")
    initial=report(roots["source"],"source-committed.json","SYNTHETIC_NATIVE_DURABILITY_WRITE")
    require(initial["counts"]=={"Sales Invoice":1,"Payment Entry":1,"GL Entry":4,"Payment Ledger Entry":2,"Lifeline Stay":1,"Lifeline Command":4,"Lifeline Receipt Intent":1,"Lifeline Shift":1,"Lifeline Shift Payment":1,"Lifeline Alert":0},"Unexpected source counts")
    for role,name in (("source","source-replay.json"),("recipient","recipient-financial-readback.json")):
        replay=report(roots[role],name,"SYNTHETIC_NATIVE_RESTART_REPLAY")
        require(replay["identical_replays"]==100 and replay["duplicate_records"]==0,"Native financial replay failed")
    return {"classification":"SCOPED_SEPARATE_HOSTED_RUNNER_DATABASE_RESTORE","commit":commit,"run":run,"attempt":attempt,"verified_files":{k:len(v) for k,v in hashes.items()},"ciphertext_sha256":s["ciphertext_sha256"],"separate_runner_fingerprints":True,"recipient_key_transfer":False,"source_counts":initial["counts"],"destination_replays":100,"duplicates":0,"native_financial_readback":"PASS","physical_separate_host":"NOT_ESTABLISHED","production_key_custody":"NOT_RUN","synthetic_attachment_tree_restore":"PASS","site_file_count":r["site_file_count"],"full_site_files_restore":"SCOPED_ATTACHMENT_DIRECTORIES_ONLY","release_authorized":False}

if __name__=="__main__":
    run=os.environ["GITHUB_RUN_ID"];attempt=os.environ["GITHUB_RUN_ATTEMPT"];commit=os.environ["GITHUB_SHA"]
    root=Path(sys.argv[1]);out=Path(sys.argv[2])
    result=summarize(root,run,attempt,commit)
    raw=subprocess.check_output(["gh","api",f"repos/musitu-reviewer/Lifeline/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100"])
    data=json.loads(raw)
    jobs={}
    for role in ("source","recipient"):
        job_name="exact_native_recovery" if os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 retained exact pair separate runner recovery" else "native_erpnext_baseline"
        matches=[j for j in data["jobs"] if j["name"]==f"{job_name} ({role})"]
        require(len(matches)==1 and matches[0]["status"]=="completed" and matches[0]["conclusion"]=="success" and matches[0]["head_sha"]==commit,"Exact completed hosted matrix job required")
        jobs[role]=matches[0]["id"]
    require(jobs["source"]!=jobs["recipient"],"Distinct hosted jobs required")
    result["source_job"]=jobs["source"];result["recipient_job"]=jobs["recipient"]
    out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
