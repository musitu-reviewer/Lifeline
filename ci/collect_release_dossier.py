"""Read-only verification of preserved, cross-commit synthetic evidence.
Never treat this dossier as a same-build release certificate.
"""
import hashlib
import json
import pathlib
import re
import sys

def require(ok, message):
    if not ok: raise ValueError(message)

def digest(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()

def inventory(root):
    require(root.is_dir() and not root.is_symlink(),"Missing evidence root")
    manifest=root/"SHA256SUMS"
    require(manifest.is_file() and not manifest.is_symlink(),"Missing source manifest")
    seen={}
    for line in manifest.read_text().splitlines():
        m=re.fullmatch(r"([0-9a-f]{64})  (.+)",line)
        require(m is not None,"Malformed source manifest")
        rel=pathlib.PurePosixPath(m[2])
        require(not rel.is_absolute() and ".." not in rel.parts and rel.parts,"Invalid evidence path")
        path=root.joinpath(*rel.parts)
        require(path.resolve().is_relative_to(root.resolve()) and path.is_file() and not path.is_symlink(),"Invalid evidence file")
        require(str(rel) not in seen and digest(path)==m[1],"Duplicate or changed evidence file")
        seen[str(rel)]=m[1]
    actual=set()
    for path in root.rglob("*"):
        require(not path.is_symlink(),"Unexpected symbolic link")
        if path.is_file() and path!=manifest:actual.add(path.relative_to(root).as_posix())
    require(bool(seen) and actual==set(seen),"Incomplete source manifest")
    return seen

def read(root,name,classification=None):
    data=json.loads((root/name).read_text())
    if classification is not None:
        require(data.get("classification")==classification and data.get("release_authorized") is False,"Unexpected report scope")
    return data

def one(rows,classification):
    hits=[r for r in rows if r.get("classification")==classification]
    require(len(hits)==1 and hits[0].get("release_authorized") is False,"Missing or ambiguous report")
    return hits[0]

def summarize(root):
    scopes={s:root/s for s in ("finance","browser","mount","security","restic","cashier")}
    hashes={s:inventory(p) for s,p in scopes.items()}
    f=scopes["finance"]
    c=one([json.loads(line) for line in (f/"native-concurrency.json").read_text().splitlines() if line.strip()],"SCOPED_NATIVE_CONCURRENT_PAYMENT")
    require(c["first_attempts"]==c["first_distinct_connections"]==c["first_acknowledged"]==c["parallel_replay_requests"]==c["replay_distinct_connections"]==100 and c["first_errors"]==[] and c["duplicate_records"]==0,"Concurrency not passed")
    require(c["committed_delta"]=={"Payment Entry":1,"GL Entry":2,"Payment Ledger Entry":1,"Lifeline Command":1,"Lifeline Receipt Intent":1,"Lifeline Shift Payment":1},"Invalid committed delta")
    a=read(f,"lost-ack-reconciliation.json","SYNTHETIC_NATIVE_LOST_ACK_RECONCILIATION")
    require(a["commit_independently_observed"] is True and a["exact_key_replay"] is True and a["duplicate_records"]==0,"Lost ack not established")
    backup=read(f,"encrypted-backup.json","SYNTHETIC_ENCRYPTED_DB_BACKUP")
    restore=read(f,"encrypted-restore.json","SYNTHETIC_ENCRYPTED_DB_RESTORE")
    replay=read(f,"encrypted-restore-readback.json","SYNTHETIC_NATIVE_RESTART_REPLAY")
    require(backup["cipher"]=="AES-256-GCM" and backup["tamper_rejected"] is True and backup["key_published"] is False and backup["archive_published"] is False,"Backup not established")
    require(restore["ciphertext_sha256"]==backup["ciphertext_sha256"] and restore["fresh_schema"] is True and restore["source_preserved_offline"] is True and restore["separate_host"]=="NOT_RUN" and replay["identical_replays"]==100 and replay["duplicate_records"]==0,"Restore not established")
    b=scopes["browser"]
    browser=one(read(b,"browser-result.json"),"ACTUAL_SANDBOXED_CHROMIUM_NATIVE_RECEPTION")
    require(all(browser[k]=="PASS" for k in ("verified_tls","login","start_stay","guest_selection","unselected_guest_denied","reload_readback")) and browser["full_financial_browser"]=="NOT_RUN","Reception qualification incomplete")
    br=read(b,"browser-readback.json","NATIVE_BROWSER_DB_READBACK")
    require(br["stay_count"]==1 and br["guest_binding"]=="PASS" and br["state"]=="ACTIVE","Native guest readback mismatch")
    cb=scopes["cashier"]
    cashier=one(read(cb,"browser-result.json"),"ACTUAL_SANDBOXED_CHROMIUM_NATIVE_RECEPTION")
    require(all(cashier[k]=="PASS" for k in ("verified_tls","login","start_stay","guest_selection","unselected_guest_denied","reload_readback","countdown_progress","unbilled_folio","shift_open","invoice","partial_cash","settlement","folio_reload")),"Cashier browser incomplete")
    require(cashier["scope"]=="SYNTHETIC_USD_CASHIER" and cashier["physical_print"]=="NOT_RUN","Unexpected cashier scope")
    cr=read(cb,"browser-readback.json","NATIVE_BROWSER_DB_READBACK")
    require(cr["stay_count"]==cr["invoice_count"]==1 and cr["payment_count"]==cr["receipt_intents"]==2 and cr["state"]=="ACTIVE" and cr["guest_binding"]=="PASS","Cashier native counts mismatch")
    require(cr["billed_minor"]=="1500" and cr["outstanding_minor"]=="0" and cr["payment_gl"]==cr["allocations"]=="PASS" and cr["physical_print"]=="NOT_RUN","Cashier settlement mismatch")
    invoice=cr["native_invoice_gl"]
    require(invoice["classification"]=="SCOPED_SYNTHETIC_NATIVE_READBACK" and invoice["release_authorized"] is False and invoice["doctype"]=="Sales Invoice" and invoice["result"]["base_debit_minor"]==invoice["result"]["base_credit_minor"]=="1500" and invoice["result"]["outstanding_minor"]=="0","Cashier native invoice GL mismatch")
    m=read(scopes["mount"],"report.json","SCOPED_UBUNTU_GUEST_NATIVE_MOUNT")
    require(m["actual_mount"]==m["actual_unmount"]=="PASS" and m["host_policy_changed"] is False and m["full_image_same_candidate"]=="NOT_ESTABLISHED","Unexpected mount evidence")
    s=read(scopes["security"],"runtime-image/summary.json","SCOPED_UBUNTU_PYTHON_SERVICE_IMAGE_SCAN")
    require(s["image_security_gate"] is False and s["severe_counts"]=={"trivy":{"critical":0,"high":7},"grype":{"critical":5,"high":93}} and s["secret_count"]==0 and not any(s["missing_coverage"].values()) and s["ignored_records"]==0,"Historical security result mismatch")
    restic=read(scopes["restic"],"report.json","SCOPED_RESTIC_PATCHED_GO_REBUILD")
    require(restic["previous_repository_restore"]=="PASS" and restic["new_backup_previous_reader"]=="PASS" and restic["full_candidate_scan"]=="NOT_RUN","Restic compatibility not established")
    return {"classification":"VERIFIED_CROSS_COMMIT_SYNTHETIC_DOSSIER_NOT_RELEASE",
            "verified_files":{k:len(v) for k,v in hashes.items()},
            "finance":{"first_acknowledged":100,"deadlocks":0,"parallel_replay":100,"duplicates":0,"lost_ack":"PASS"},
            "recovery":{"encrypted_backup":"PASS","tamper_rejected":True,"fresh_database_restore":"PASS","separate_host":"NOT_RUN"},
            "browser":{"tls":"PASS","guest_binding":"PASS","native_reception":"PASS","full_financial_browser":"NOT_RUN"},
            "cashier_browser":{"native_synthetic_settlement":"PASS","invoice_minor":"1500","outstanding_minor":"0","native_payments":2,"original_receipt_intents":2,"physical_print":"NOT_RUN","final_runtime_requalification":"REQUIRED"},
            "mount":{"isolated_guest":"PASS","final_image_binary_match":"NOT_ESTABLISHED"},
            "security":{"historical_combined_scope":"FAIL","severe_counts":s["severe_counts"],"secret_count":0,"final_runtime":"NOT_ESTABLISHED"},
            "restic":{"compatibility":"PASS_SCOPED","integrated_scan":"NOT_RUN"},
            "all_release_gates":{f"G{i}":"OPEN" for i in range(12)},
            "same_build":False,"production_installer":False,"release_authorized":False}

if __name__=="__main__":
    result=summarize(pathlib.Path(sys.argv[1]))
    result["source_references"]=json.loads(pathlib.Path(sys.argv[2]).read_text())["inputs"]
    result["dossier_commit"]=sys.argv[3]
    pathlib.Path(sys.argv[4]).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result))
