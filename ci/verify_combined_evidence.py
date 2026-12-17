"""Independent, read-only review of one combined-runtime artifact; never a release decision."""
import json,pathlib,re,sys
from collect_release_dossier import inventory,read,one,require
from verify_native_tari_gateway import check_records,check_speech
from verify_tari_runtime_image import review as review_model
from verify_pdfkit_retirement import retirement_report
from verify_flow_exact_pair import read_pair as verify_flow_pair
from verify_native_flow_site import read_pair as verify_native_flow
from phase1_risk import evaluate as evaluate_phase1_risk

def bind_image(root):
    values=[(root/name).read_text().strip() for name in
            ("combined-image-id.txt","runtime-image/image-id.txt","native-browser/browser-image-id.txt")]
    native=read(root,"native-runtime-result.json","EXACT_COMBINED_IMAGE_NATIVE_FINANCIAL_QUALIFICATION")
    values.append(native["image_id"])
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",values[0]) is not None and len(set(values))==1,
            "Scan, finance and browser image identities differ")
    require(type(native["native_exit"]) is int and native["native_exit"]==0 and
            native["network"]=="none" and native["runtime_packages_reinstalled"] is False,
            "Native financial runtime not qualified")
    return values[0]

def verify_distinct_payments(rows):
    first=one(rows,"NATIVE_DISTINCT_FIRST_WAVE")
    wave=one(rows,"SCOPED_NATIVE_DISTINCT_PARTIAL_PAYMENT_WAVE")
    require(all(type(first.get(k)) is int and first[k]==100 for k in ("workers","acknowledged")) and first.get("errors")=={},"Distinct first wave failed")
    require(all(type(wave.get(k)) is int and wave[k]==100 for k in ("first_attempts","acknowledged","distinct_connections","parallel_replays","replay_connections")),"Distinct concurrency or replay incomplete")
    require(type(wave.get("distinct_commands")) is int and wave["distinct_commands"]==10 and type(wave.get("copies_per_command")) is int and wave["copies_per_command"]==10,"Unexpected distinct command grouping")
    expected={"Payment Entry":10,"GL Entry":20,"Payment Ledger Entry":10,"Lifeline Command":10,"Lifeline Receipt Intent":10,"Lifeline Shift Payment":10}
    require(wave.get("committed_delta")==expected and all(type(v) is int for v in wave["committed_delta"].values()),"Unexpected distinct posting delta")
    require(wave.get("outstanding_minor")==wave.get("shift_difference_minor")=="0" and wave.get("shift_expected_minor")=="5500" and type(wave.get("duplicate_records")) is int and wave["duplicate_records"]==0,"Distinct payment reconciliation failed")
    return wave

def verify_flow_lifecycle(root,image):
    require(all((root/name).is_file() for name in ("flow-lifecycle.json","flow-lifecycle-identity.json")),
            "Flow lifecycle evidence missing")
    identity=read(root,"flow-lifecycle-identity.json")
    report=read(root,"flow-lifecycle.json")
    require(identity.get("classification")=="EXACT_COMBINED_FLOW_LIFECYCLE" and
            identity.get("release_authorized") is False and identity.get("image_id")==image and
            type(identity.get("exit")) is int and identity["exit"]==0 and
            identity.get("network")=="none" and identity.get("agent_execution")=="NOT_RUN",
            "Flow lifecycle image identity or runtime isolation differs")
    require(report.get("classification")=="SCOPED_PUBLISHER_FLOW_DAEMON_LIFECYCLE" and
            report.get("release_authorized") is False and all(report.get(k)=="PASS" for k in
            ("startup","health","idempotent_start","restart","shutdown","start_after_stop","nonroot_uid_gid")) and
            report.get("no_effective_capabilities") is True and report.get("private_socket") is True and
            report.get("external_network") is False and report.get("state_directory_marker_preserved") is True and
            report.get("agent_execution")=="NOT_RUN" and report.get("tenant_session_persistence")=="NOT_RUN" and
            report.get("scheduler")=="NOT_RUN" and report.get("final_image")=="NOT_RUN" and
            report.get("unprovisioned_read_denied_statuses")==[401,401,401],
            "Flow lifecycle restricted daemon evidence incomplete")
    return report

def verify_scheduler_lifecycle(root,image):
    reports={"scheduler-prepare.json":"SCOPED_SCHEDULER_PREPARE",
             "scheduler-observe.json":"SCOPED_NATIVE_SCHEDULER_EXECUTION",
             "scheduler-stopped.json":"SCOPED_NATIVE_SCHEDULER_STOP",
             "scheduler-restart.json":"SCOPED_NATIVE_SCHEDULER_RESTART",
             "scheduler-final-stop.json":"SCOPED_NATIVE_SCHEDULER_STOP",
             "scheduler-worker-stop.json":"SCOPED_NATIVE_RQ_WORKER_STOP"}
    d=root/"native-scheduler"
    require((root/"scheduler-runtime-result.json").is_file() and all((d/name).is_file() for name in reports),
            "Scheduler lifecycle evidence missing")
    identity=read(root,"scheduler-runtime-result.json")
    require(identity.get("classification")=="EXACT_COMBINED_IMAGE_NATIVE_SCHEDULER_QUALIFICATION" and
            identity.get("release_authorized") is False and identity.get("image_id")==image and
            type(identity.get("native_exit")) is int and identity["native_exit"]==0 and
            identity.get("network")=="none" and identity.get("runtime_packages_reinstalled") is False,
            "Scheduler lifecycle image identity or runtime isolation differs")
    data={name:read(d,name) for name in reports}
    require(all(row.get("classification")==reports[name] and row.get("release_authorized") is False
                for name,row in data.items()),"Scheduler lifecycle evidence scope differs")
    prepare=data["scheduler-prepare.json"]
    observe=data["scheduler-observe.json"]
    restart=data["scheduler-restart.json"]
    worker=data["scheduler-worker-stop.json"]
    def exact_int(row,key,value):
        return type(row.get(key)) is int and row[key]==value
    require(prepare.get("registered_job")=="lifeline_hospitality.api.scan_due" and exact_int(prepare,"enabled_jobs",1) and
            observe.get("scheduler_lock")=="PASS" and observe.get("native_job_log")=="Complete" and
            exact_int(observe,"alert_count",1) and exact_int(observe,"financial_mutations",0) and
            restart.get("scheduler_lock")=="PASS" and type(restart.get("completed_jobs")) is int and restart["completed_jobs"]>=2 and
            exact_int(restart,"duplicate_alerts",0) and exact_int(restart,"financial_mutations",0) and
            all(data[name].get("scheduler_lock_released") is True and exact_int(data[name],"persisted_alerts",1)
                for name in ("scheduler-stopped.json","scheduler-final-stop.json")) and
            worker.get("process_exited") is True and type(worker.get("exit_code")) is int and worker["exit_code"] in (0,143),
            "Scheduler lifecycle execution, restart or shutdown incomplete")
    return restart

def verify_pdfkit_native(root,image):
    scan_dir=root/"runtime-image"
    def load(name):
        return json.loads((scan_dir/name).read_text())
    package=retirement_report(image_id=(scan_dir/"image-id.txt").read_text().strip(),expected_image=image,
        python_inventory=load("python-inventory.json"),trivy=load("trivy.json"),syft=load("syft.json"),grype=load("grype.json"))
    require(package["retired_from_package_evidence"] is True and package==read(root,"pdfkit-retirement-coverage.json"),"PDFKit package retirement not independently verified")
    require(load("python-inventory.json").get("frappe")=="16.65.0+lifeline.pdf2","Exact renderer distribution differs")
    integration=read(root,"pdfkit-runtime-integration.json","SCOPED_CUMULATIVE_PDFKIT_SOURCE_INTEGRATION")
    require(integration["frappe_version"]=="16.65.0+lifeline.pdf2" and integration["source_preimages_and_postimages"]==integration["wheel_payload_delta"]==integration["pip_check"]=="PASS" and integration["pdfkit_module_absent"] is integration["pdfkit_distribution_absent"] is integration["other_distributions_unchanged"] is True,"Exact source integration incomplete")
    return verify_native_print(root)


def verify_native_print(root):
    f=root/"native-financial"
    native=read(f,"pdfkit-free-native-report.json","SCOPED_NATIVE_PDFKIT_FREE_FINANCIAL_PRINT")
    require(native["pdfkit_distribution_absent"] is native["pdfkit_module_absent"] is native["guest_denied"] is native["unsupported_renderer_denied"] is True and type(native["financial_mutations"]) is int and native["financial_mutations"]==0 and native["physical_print"]=="NOT_RUN","Native renderer isolation or read-only contract incomplete")
    expected={"invoice":(1,False),"invoice_encrypted":(1,True),"payment":(2,False),"payment_encrypted":(2,True),"merged":(3,False),"folio":(1,False),"attached_invoice":(1,False)}
    require(set(native["documents"])==set(expected),"Native document coverage incomplete")
    for name,(pages,encrypted) in expected.items():
        row=native["documents"][name]
        require(type(row["pages"]) is int and row["pages"]==pages and row["encrypted"] is encrypted and row["text_readback"]==row["geometry"]=="PASS" and re.fullmatch(r"[a-f0-9]{64}",row["sha256"]) is not None,"Native document qualification differs: "+name)
    assets=read(f,"native-print-asset-readback.json")
    require(set(assets)=={"print_format.bundle.css","print.bundle.css","print.bundle.js"} and all(re.fullmatch(r"[a-f0-9]{64}",x) for x in assets.values()),"Native print asset readback missing")
    return native

def verify_native_financial(root):
    f=root/"native-financial"
    rows=[json.loads(line) for line in (f/"native-concurrency.json").read_text().splitlines() if line.strip()]
    distinct=verify_distinct_payments(rows)
    concurrency=one(rows,
                    "SCOPED_NATIVE_CONCURRENT_PAYMENT")
    require(all(concurrency[k]==100 for k in ("first_attempts","first_distinct_connections","first_acknowledged",
            "parallel_replay_requests","replay_distinct_connections")) and
            concurrency["first_errors"]==[] and concurrency["duplicate_records"]==0,"Concurrent payments incomplete")
    require(concurrency["committed_delta"]=={"Payment Entry":1,"GL Entry":2,"Payment Ledger Entry":1,
            "Lifeline Command":1,"Lifeline Receipt Intent":1,"Lifeline Shift Payment":1},"Unexpected native posting delta")
    lost=read(f,"lost-ack-reconciliation.json","SYNTHETIC_NATIVE_LOST_ACK_RECONCILIATION")
    require(lost["commit_independently_observed"] is True and lost["exact_key_replay"] is True and
            lost["duplicate_records"]==0,"Lost response reconciliation incomplete")
    backup=read(f,"encrypted-backup.json","SYNTHETIC_ENCRYPTED_DB_BACKUP")
    restore=read(f,"encrypted-restore.json","SYNTHETIC_ENCRYPTED_DB_RESTORE")
    replay=read(f,"encrypted-restore-readback.json","SYNTHETIC_NATIVE_RESTART_REPLAY")
    require(backup["cipher"]=="AES-256-GCM" and backup["tamper_rejected"] is True and
            backup["key_published"] is False and backup["archive_published"] is False and
            restore["ciphertext_sha256"]==backup["ciphertext_sha256"] and restore["fresh_schema"] is True and
            restore["source_preserved_offline"] is True and replay["identical_replays"]==100 and
            replay["duplicate_records"]==0,"Backup and restore incomplete")
    require(all((f/name).is_file() for name in ("encrypted-attachments-backup.json","encrypted-attachments-restore.json","source-attachments.json","restored-attachments.json")),"Exact-image attachment recovery evidence missing")
    ab=read(f,"encrypted-attachments-backup.json","SYNTHETIC_EXACT_IMAGE_ATTACHMENT_BACKUP")
    ar=read(f,"encrypted-attachments-restore.json","SYNTHETIC_EXACT_IMAGE_ATTACHMENT_RESTORE")
    seed=read(f,"source-attachments.json","SCOPED_NATIVE_RECOVERY_ATTACHMENTS")
    restored=read(f,"restored-attachments.json","SCOPED_NATIVE_RECOVERY_ATTACHMENTS")
    require(ab["tamper_rejected"] is True and ab["key_published"] is ab["archive_published"] is False and
            ar["fresh_destination"] is ar["source_preserved"] is True and ar["attachment_bytes"]=="PASS" and
            ar["physical_host"]=="NOT_RUN" and all(re.fullmatch(r"[a-f0-9]{64}",ab[k]) and ab[k]==ar[k] for k in ("ciphertext_sha256","site_file_manifest_sha256")) and
            type(ab["site_file_count"]) is int and ab["site_file_count"]==ar["site_file_count"]>=2 and seed["phase"]=="seed" and restored["phase"]=="verify" and
            seed["native_binding"]==restored["native_binding"]=="PASS" and seed["attachments"]==restored["attachments"] and
            len(restored["attachments"])==2 and {x["private"] for x in restored["attachments"]}=={True,False} and
            all(type(x["private"]) is bool and type(x["bytes"]) is int and x["bytes"]>0 and re.fullmatch(r"[a-f0-9]{64}",x["sha256"]) for x in restored["attachments"]),"Exact-image attachment recovery incomplete")
    return distinct



def verify_native_banking(root,image):
    identity=read(root,"banking-runtime-result.json","EXACT_COMBINED_IMAGE_NATIVE_BANKING_QUALIFICATION")
    require(identity.get("image_id")==image and type(identity.get("native_exit")) is int and identity["native_exit"]==0 and identity.get("network")=="none" and identity.get("runtime_packages_reinstalled") is False,"Native banking image identity or isolation differs")
    row=read(root/"native-banking","native-banking-reconciliation.json","SCOPED_NATIVE_SYNTHETIC_BANK_RECONCILIATION")
    expected={"invoice_minor":"1500","cash_minor":"500","bank_recorded_minor":"1000","provider_status":"NOT_VERIFIED","native_statement_matching":"PASS","native_reconciliation":"PASS","shift_expected_minor":"1500","shift_difference_minor":"0","browser":"NOT_RUN","socket_lifecycle":"NOT_RUN","live_provider":"NOT_RUN","whole_runtime":"SCOPED_EXACT_APP_IMAGE"}
    require(all(row.get(k)==val for k,val in expected.items()),"Native banking reconciliation evidence incomplete")
    require(all(row.get(k) is True for k in ("cash_clearance_isolated","guest_denied","operator_oracle_manager_denied","original_ledger_unchanged")) and type(row.get("duplicate_reconciliation_rejected")) is bool,"Native banking authority or ledger preservation incomplete")
    require(type(row.get("split_replays")) is int and row["split_replays"]==10 and type(row.get("duplicate_financial_records")) is int and row["duplicate_financial_records"]==0,"Native banking duplicate prevention incomplete")
    return row

def verify_archive_native(root,image):
    native=read(root,"native-runtime-result.json","EXACT_COMBINED_IMAGE_NATIVE_FINANCIAL_QUALIFICATION")
    require(native["image_id"]==image and type(native["native_exit"]) is int and native["native_exit"]==0 and native["network"]=="none" and native["runtime_packages_reinstalled"] is False,"Reimport native image identity or isolation differs")
    verify_native_financial(root)
    verify_native_print(root)
    verify_scheduler_lifecycle(root,image)
    verify_native_banking(root,image)
    return {"classification":"SCOPED_REIMPORTED_NATIVE_ACCEPTANCE_NOT_RELEASE","image_id":image,"finance":"PASS","financial_requests":400,"database_restore":"PASS","attachment_restore":"PASS","financial_print":"PASS","scheduler":"PASS","banking":"PASS","release_authorized":False}


def verify_native_browser(root,image):
    require((root/"native-browser/browser-image-id.txt").read_text().strip()==image,"Native browser image identity differs")
    b=root/"native-browser"
    browser=one(read(b,"browser-result.json"),"ACTUAL_SANDBOXED_CHROMIUM_NATIVE_RECEPTION")
    require(all(browser[k]=="PASS" for k in ("verified_tls","login","start_stay","guest_selection",
            "unselected_guest_denied","reload_readback","invoice","partial_cash","settlement","folio_reload",
            "explicit_checkout","dirty_room_reload","shift_close","native_visual_alert","visual_alert_acknowledgment",
            "visual_alert_reload")),"Browser acceptance incomplete")
    br=read(b,"browser-readback.json","NATIVE_BROWSER_DB_READBACK")
    require(br["stay_count"]==br["invoice_count"]==1 and br["payment_count"]==br["receipt_intents"]==2 and
            br["guest_binding"]==br["payment_gl"]==br["allocations"]==br["explicit_checkout"]=="PASS" and
            br["billed_minor"]=="1500" and br["outstanding_minor"]=="0" and br["room_readiness"]=="DIRTY",
            "Independent cashier readback failed")
    require(browser.get("banking_browser")=="PASS_SCOPED_READ_ONLY" and
            browser.get("banking_reload")=="PASS" and browser.get("banking_socket_lifecycle")=="NOT_RUN",
            "Banking browser acceptance incomplete")
    shift=br.get("shift_reconciliation")
    require(br.get("banking_statement_unchanged") is True and br.get("banking_statement_minor")=="1000" and
            type(br.get("banking_financial_mutations")) is int and br["banking_financial_mutations"]==0 and
            isinstance(shift,dict) and shift.get("state")=="CLOSED" and
            shift.get("counted_minor")==shift.get("expected_minor")=="2500" and
            shift.get("difference_minor")==shift.get("ledger_difference_minor")=="0",
            "Banking browser independent financial readback failed")
    require(browser["physical_audio"]==browser["physical_print"]==br["physical_audio"]==br["physical_print"]=="NOT_RUN",
            "Unexpected physical acceptance claim")
    return br


def verify_native_tari(root,image):
    t=root/"native-tari"
    identity=read(t,"image-identity.json","EXACT_COMBINED_APP_IMAGE_TARI_GATEWAY")
    require(identity["app_image_id"]==image and re.fullmatch(r"sha256:[a-f0-9]{64}",identity["model_sidecar_image_id"]) and identity["app_network"]==identity["model_network"]=="none" and identity["runtime_packages_reinstalled"] is False and identity["native_authority"]=="PASS" and identity["model_sidecar_security"]=="PASS_SCOPED_EXACT_MODEL_IMAGE" and identity["physical_audio"]=="NOT_RUN","Tari image identity or qualification scope differs")
    admission=read(t,"native/runtime-admission.json","PREINSTALLED_COMBINED_RUNTIME")
    require(admission["packages_reinstalled"] is False,"Tari runtime reinstalled")
    model=read(t,"gateway-model-build.json","SCOPED_TARI_GATEWAY_MODEL_BUILD")
    require(model["offline_build"]=="PASS" and all(re.fullmatch(r"[a-f0-9]{64}",model[k]) for k in ("model_sha256","server_sha256")),"Tari model artifact identity missing")
    require((t/"model-runtime/report.json").is_file(),"Exact model security evidence missing")
    model_scan=review_model(t/"model-runtime")
    require(model_scan==read(t/"model-runtime","report.json","SCOPED_EXACT_TARI_MODEL_IMAGE_QUALIFICATION") and
            model_scan["image_id"]==identity["model_sidecar_image_id"] and model_scan["model_image_security_gate"] is True and
            all(model_scan[k]==model[k] for k in ("model_sha256","server_sha256")),"Exact gateway model security evidence differs")
    check_records([json.loads(line) for line in (t/"native/native-tari-gateway.json").read_text().splitlines() if line.strip()],combined=True)
    return identity


def verify_native_speech(root,identity):
    t=root/"native-tari"
    require(identity.get("speech")=="PASS_SCOPED_EXACT_PAIR","Exact-pair speech acceptance absent")
    native=check_records([json.loads(line) for line in (t/"native/native-tari-gateway.json").read_text().splitlines() if line.strip()],combined=True)
    check_speech(native,(t/"native/native-speech-payload-sha256.txt").read_text())
    return "PASS_SCOPED_EXACT_PAIR"


def verify_archive_pair(root,image,model):
    verify_native_browser(root,image)
    verify_flow_lifecycle(root,image)
    identity=verify_native_tari(root,image)
    require(identity["model_sidecar_image_id"]==model,"Reimport Tari model identity differs")
    speech=verify_native_speech(root,identity)
    verify_flow_pair(root/"native-tari",image,model)
    verify_native_flow(root/"native-tari",image,model)
    t=root/"native-tari"
    require((t/"reimport-model-payload.txt").read_bytes()==(t/"model-runtime/image-payload-sha256.txt").read_bytes(),"Reimport Tari payload differs")
    return {"classification":"SCOPED_REIMPORTED_APP_MODEL_PAIR_NOT_RELEASE","app_image_id":image,"model_image_id":model,"browser":"PASS","flow_daemon":"PASS","flow_local_sessions":"PASS_SCOPED_EXACT_PAIR","native_flow_site":"PASS_SCOPED_EXACT_PAIR","tari_gateway":"PASS","tari_speech":speech,"release_authorized":False}


def review(root):
    files=inventory(root)
    image=bind_image(root)
    scan=read(root,"runtime-image/summary.json","SCOPED_UBUNTU_PYTHON_SERVICE_IMAGE_SCAN")
    require(scan["phase1_security_gate"] is True and scan["secret_count"]==0 and
            scan["ignored_records"]==0 and not any(scan["missing_coverage"].values()) and scan["runtime_exit"]==0,
            "Security or package coverage failed")
    counts=scan["severe_counts"]
    d=root/"runtime-image"
    def raw(name):return json.loads((d/name).read_text())
    proof=raw("shadow-package-proof.json") if (d/"shadow-package-proof.json").is_file() else None
    risk=evaluate_phase1_risk(raw("trivy.json"),raw("syft.json"),raw("grype.json"),(d/"dpkg.tsv").read_text(),proof,image)
    require(risk["accepted"] is True and risk==scan["phase1_residual_risk"],"Independent residual risk evaluation failed")
    require(set(counts)=={"trivy","grype"} and all(
        type(r["critical"]) is int and r["critical"]==0 and
        type(r["high"]) is int and r["high"]==len(risk["records"][name])<=2 for name,r in counts.items()) and
        scan["image_security_gate"] is (not any(r["high"] for r in counts.values())),
        "Raw severity count or strict verdict differs")
    verify_pdfkit_native(root,image)
    verify_flow_lifecycle(root,image)
    verify_scheduler_lifecycle(root,image)
    desk=read(root,"integrated-desk.json","SCOPED_COMBINED_DESK_BENCH_RUNTIME")
    require(desk["bundles"]==86 and desk["asset_byte_match"]==desk["bench_pip_check"]=="PASS",
            "Desk or Bench incomplete")
    coverage=read(root,"integrated-desk-coverage.json","SCOPED_COMBINED_DESK_BENCH_SCANNER_COVERAGE")
    require(coverage["coverage_pass"] is True and not any(coverage["missing"].values()) and
            coverage["expected_bench_python"]>0 and coverage["expected_node"]>0,"Desk scanner coverage failed")
    media=read(root,"integrated-media.json","SCOPED_INTEGRATED_RUNTIME_MEDIA")
    require(media["exact_extension"]==media["system_ffmpeg_linkage"]=="PASS" and
            media["image_formats"]==4 and media["video_frames"]==10,"Media incomplete")
    distinct=verify_native_financial(root)
    verify_native_banking(root,image)
    verify_native_browser(root,image)
    tari_identity=verify_native_tari(root,image)
    speech=verify_native_speech(root,tari_identity)
    verify_flow_pair(root/"native-tari",image,tari_identity["model_sidecar_image_id"])
    verify_native_flow(root/"native-tari",image,tari_identity["model_sidecar_image_id"])
    return {"classification":"INDEPENDENT_SAME_IMAGE_SYNTHETIC_QUALIFICATION_NOT_RELEASE",
            "image_id":image,"verified_files":len(files),"security":counts,"phase1_residual_risk":risk,"desk_bundles":86,"media":"PASS",
            "pdfkit_retirement":"PASS_SCOPED_EXACT_APP_IMAGE","finance":"PASS","financial_concurrent_requests":400,"distinct_payment_commands":distinct["distinct_commands"],"native_banking":"PASS_SCOPED_EXACT_APP_IMAGE","browser":"PASS","same_host_restore":"PASS","same_image_attachment_restore":"PASS","separate_host":"NOT_ESTABLISHED",
            "flow_daemon":"PASS_SCOPED_EXACT_APP_IMAGE","flow_local_sessions":"PASS_SCOPED_EXACT_PAIR","native_flow_site":"PASS_SCOPED_EXACT_PAIR","flow_scheduler":"PASS_SCOPED_EXACT_APP_IMAGE","offline_tari":"PASS_SCOPED_EXACT_APP_IMAGE","tari_speech":speech,"model_sidecar_security":"PASS_SCOPED_EXACT_MODEL_IMAGE","physical_hardware":"NOT_RUN",
            "commercial_acceptance":"NOT_ESTABLISHED","release_authorized":False}

if __name__=="__main__":
    print(json.dumps(review(pathlib.Path(sys.argv[1])),indent=2))
