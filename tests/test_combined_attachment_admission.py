"""Combined admission must reject database-only recovery evidence."""
import hashlib,json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from verify_combined_evidence import review
from test_combined_tari_evidence import records

class CombinedAttachmentAdmission(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=pathlib.Path(tmp.name);self.image="sha256:"+"a"*64
        self.build_legacy_evidence()
    def raw(self,name,body):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body)
    def report(self,name,classification,**fields):
        self.raw(name,json.dumps({"classification":classification,"release_authorized":False,**fields}))
    def manifest(self):
        rows=[]
        for p in sorted(self.root.rglob("*")):
            if p.is_file() and p.name!="SHA256SUMS":
                rows.append(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.relative_to(self.root).as_posix())
        self.raw("SHA256SUMS","\n".join(rows)+"\n")
    def build_legacy_evidence(self):
        for name in ("combined-image-id.txt","runtime-image/image-id.txt","native-browser/browser-image-id.txt"):
            self.raw(name,self.image+"\n")
        self.report("native-runtime-result.json","EXACT_COMBINED_IMAGE_NATIVE_FINANCIAL_QUALIFICATION",image_id=self.image,native_exit=0,network="none",runtime_packages_reinstalled=False)
        self.report("flow-lifecycle-identity.json","EXACT_COMBINED_FLOW_LIFECYCLE",image_id=self.image,exit=0,network="none",agent_execution="NOT_RUN")
        self.report("scheduler-runtime-result.json","EXACT_COMBINED_IMAGE_NATIVE_SCHEDULER_QUALIFICATION",image_id=self.image,native_exit=0,network="none",runtime_packages_reinstalled=False)
        self.report("native-scheduler/scheduler-prepare.json","SCOPED_SCHEDULER_PREPARE",registered_job="lifeline_hospitality.api.scan_due",enabled_jobs=1)
        self.report("native-scheduler/scheduler-observe.json","SCOPED_NATIVE_SCHEDULER_EXECUTION",scheduler_lock="PASS",native_job_log="Complete",alert_count=1,financial_mutations=0)
        self.report("native-scheduler/scheduler-restart.json","SCOPED_NATIVE_SCHEDULER_RESTART",scheduler_lock="PASS",completed_jobs=2,duplicate_alerts=0,financial_mutations=0)
        for name in ("scheduler-stopped.json","scheduler-final-stop.json"):
            self.report("native-scheduler/"+name,"SCOPED_NATIVE_SCHEDULER_STOP",scheduler_lock_released=True,persisted_alerts=1)
        self.report("native-scheduler/scheduler-worker-stop.json","SCOPED_NATIVE_RQ_WORKER_STOP",process_exited=True,exit_code=0)
        self.report("flow-lifecycle.json","SCOPED_PUBLISHER_FLOW_DAEMON_LIFECYCLE",
                    startup="PASS",health="PASS",idempotent_start="PASS",restart="PASS",shutdown="PASS",
                    start_after_stop="PASS",nonroot_uid_gid="PASS",no_effective_capabilities=True,
                    private_socket=True,external_network=False,state_directory_marker_preserved=True,
                    unprovisioned_read_denied_statuses=[401,401,401],tenant_session_persistence="NOT_RUN",
                    agent_execution="NOT_RUN",scheduler="NOT_RUN",final_image="NOT_RUN")
        self.report("runtime-image/summary.json","SCOPED_UBUNTU_PYTHON_SERVICE_IMAGE_SCAN",image_security_gate=True,phase1_security_gate=True,secret_count=0,ignored_records=0,missing_coverage={},runtime_exit=0,severe_counts={k:{"critical":0,"high":0} for k in ("trivy","grype")})
        # Synthetic unit-test scanner/renderer records, never real release evidence.
        from verify_pdfkit_retirement import retirement_report
        py={"frappe":"16.65.0+lifeline.pdf2","plutoprint":"0.23.0"}
        trivy={"Metadata":{"OS":{"Family":"ubuntu","Name":"26.04"}},"Results":[{"Type":"python-pkg","Packages":[{"Name":k,"Version":v} for k,v in py.items()]}]}
        syft={"distro":{"id":"ubuntu","versionID":"26.04"},"artifacts":[{"name":k,"version":v,"type":"python"} for k,v in py.items()]}
        grype={"matches":[]}
        for name,data in (("python-inventory.json",py),("trivy.json",trivy),("syft.json",syft),("grype.json",grype)):
            self.raw("runtime-image/"+name,json.dumps(data))
        from phase1_risk import OWNER
        self.raw("runtime-image/dpkg.tsv","synthetic\t1.0\tinstalled\n")
        summary=json.loads((self.root/"runtime-image/summary.json").read_text())
        summary["phase1_residual_risk"]={"classification":"SCOPED_PHASE1_RESIDUAL_RISK_NOT_RELEASE","owner_checkpoint":OWNER,"image_id":self.image,"accepted":True,"release_authorized":False,"records":{"trivy":[],"grype":[]},"reason":"ZERO_SEVERE"}
        self.raw("runtime-image/summary.json",json.dumps(summary))
        self.raw("pdfkit-retirement-coverage.json",json.dumps(retirement_report(
            image_id=self.image,expected_image=self.image,python_inventory=py,trivy=trivy,syft=syft,grype=grype)))
        self.report("pdfkit-runtime-integration.json","SCOPED_CUMULATIVE_PDFKIT_SOURCE_INTEGRATION",
                    frappe_version="16.65.0+lifeline.pdf2",source_preimages_and_postimages="PASS",
                    wheel_payload_delta="PASS",pip_check="PASS",pdfkit_module_absent=True,
                    pdfkit_distribution_absent=True,other_distributions_unchanged=True)
        documents={name:{"pages":pages,"encrypted":encrypted,"text_readback":"PASS",
                         "geometry":"PASS","sha256":"a"*64}
                   for name,pages,encrypted in (("invoice",1,False),("invoice_encrypted",1,True),
                       ("payment",2,False),("payment_encrypted",2,True),("merged",3,False),
                       ("folio",1,False),("attached_invoice",1,False))}
        self.report("native-financial/pdfkit-free-native-report.json","SCOPED_NATIVE_PDFKIT_FREE_FINANCIAL_PRINT",
                    pdfkit_distribution_absent=True,pdfkit_module_absent=True,guest_denied=True,
                    unsupported_renderer_denied=True,financial_mutations=0,physical_print="NOT_RUN",documents=documents)
        self.raw("native-financial/native-print-asset-readback.json",json.dumps({
            k:"b"*64 for k in ("print_format.bundle.css","print.bundle.css","print.bundle.js")}))
        self.report("banking-runtime-result.json","EXACT_COMBINED_IMAGE_NATIVE_BANKING_QUALIFICATION",image_id=self.image,native_exit=0,network="none",runtime_packages_reinstalled=False)
        self.report("native-banking/native-banking-reconciliation.json","SCOPED_NATIVE_SYNTHETIC_BANK_RECONCILIATION",invoice_minor="1500",cash_minor="500",bank_recorded_minor="1000",provider_status="NOT_VERIFIED",native_statement_matching="PASS",native_reconciliation="PASS",cash_clearance_isolated=True,guest_denied=True,operator_oracle_manager_denied=True,split_replays=10,duplicate_reconciliation_rejected=True,duplicate_financial_records=0,original_ledger_unchanged=True,shift_expected_minor="1500",shift_difference_minor="0",browser="NOT_RUN",socket_lifecycle="NOT_RUN",live_provider="NOT_RUN",whole_runtime="SCOPED_EXACT_APP_IMAGE")
        self.report("integrated-desk.json","SCOPED_COMBINED_DESK_BENCH_RUNTIME",bundles=86,asset_byte_match="PASS",bench_pip_check="PASS")
        self.report("integrated-desk-coverage.json","SCOPED_COMBINED_DESK_BENCH_SCANNER_COVERAGE",coverage_pass=True,missing={},expected_bench_python=1,expected_node=1)
        self.report("integrated-media.json","SCOPED_INTEGRATED_RUNTIME_MEDIA",exact_extension="PASS",system_ffmpeg_linkage="PASS",image_formats=4,video_frames=10)
        f="native-financial/"
        self.report(f+"native-concurrency.json","SCOPED_NATIVE_CONCURRENT_PAYMENT",first_attempts=100,first_distinct_connections=100,first_acknowledged=100,parallel_replay_requests=100,replay_distinct_connections=100,first_errors=[],duplicate_records=0,committed_delta={"Payment Entry":1,"GL Entry":2,"Payment Ledger Entry":1,"Lifeline Command":1,"Lifeline Receipt Intent":1,"Lifeline Shift Payment":1})
        concurrency_path=f+"native-concurrency.json"
        same=json.loads((self.root/concurrency_path).read_text())
        distinct_first={"classification":"NATIVE_DISTINCT_FIRST_WAVE","workers":100,
                        "acknowledged":100,"errors":{},"release_authorized":False}
        distinct={"classification":"SCOPED_NATIVE_DISTINCT_PARTIAL_PAYMENT_WAVE",
                  "first_attempts":100,"distinct_commands":10,"copies_per_command":10,
                  "acknowledged":100,"distinct_connections":100,"parallel_replays":100,
                  "replay_connections":100,"committed_delta":{"Payment Entry":10,"GL Entry":20,
                  "Payment Ledger Entry":10,"Lifeline Command":10,"Lifeline Receipt Intent":10,
                  "Lifeline Shift Payment":10},"outstanding_minor":"0","shift_expected_minor":"5500",
                  "shift_difference_minor":"0","duplicate_records":0,"release_authorized":False}
        self.raw(concurrency_path,"\n".join(json.dumps(r) for r in (same,distinct_first,distinct))+"\n")
        self.report(f+"lost-ack-reconciliation.json","SYNTHETIC_NATIVE_LOST_ACK_RECONCILIATION",commit_independently_observed=True,exact_key_replay=True,duplicate_records=0)
        self.report(f+"encrypted-backup.json","SYNTHETIC_ENCRYPTED_DB_BACKUP",cipher="AES-256-GCM",tamper_rejected=True,key_published=False,archive_published=False,ciphertext_sha256="b"*64)
        self.report(f+"encrypted-restore.json","SYNTHETIC_ENCRYPTED_DB_RESTORE",ciphertext_sha256="b"*64,fresh_schema=True,source_preserved_offline=True)
        self.report(f+"encrypted-restore-readback.json","SYNTHETIC_NATIVE_RESTART_REPLAY",identical_replays=100,duplicate_records=0)
        keys=("verified_tls","login","start_stay","guest_selection","unselected_guest_denied","reload_readback","invoice","partial_cash","settlement","folio_reload","explicit_checkout","dirty_room_reload","shift_close","native_visual_alert","visual_alert_acknowledgment","visual_alert_reload")
        self.raw("native-browser/browser-result.json",json.dumps([{"classification":"ACTUAL_SANDBOXED_CHROMIUM_NATIVE_RECEPTION","release_authorized":False,"physical_audio":"NOT_RUN","physical_print":"NOT_RUN",**{k:"PASS" for k in keys},"banking_browser":"PASS_SCOPED_READ_ONLY","banking_reload":"PASS","banking_socket_lifecycle":"NOT_RUN"}]))
        self.report("native-browser/browser-readback.json","NATIVE_BROWSER_DB_READBACK",stay_count=1,invoice_count=1,payment_count=2,receipt_intents=2,guest_binding="PASS",payment_gl="PASS",allocations="PASS",explicit_checkout="PASS",billed_minor="1500",outstanding_minor="0",room_readiness="DIRTY",banking_statement_unchanged=True,banking_statement_minor="1000",banking_financial_mutations=0,shift_reconciliation={"state":"CLOSED","counted_minor":"2500","expected_minor":"2500","difference_minor":"0","ledger_difference_minor":"0"},physical_audio="NOT_RUN",physical_print="NOT_RUN")
        self.report("native-tari/image-identity.json","EXACT_COMBINED_APP_IMAGE_TARI_GATEWAY",app_image_id=self.image,model_sidecar_image_id="sha256:"+"c"*64,app_network="none",model_network="none",runtime_packages_reinstalled=False,native_authority="PASS",model_sidecar_security="PASS_SCOPED_EXACT_MODEL_IMAGE",physical_audio="NOT_RUN",speech="PASS_SCOPED_EXACT_PAIR")
        self.report("native-tari/native/runtime-admission.json","PREINSTALLED_COMBINED_RUNTIME",packages_reinstalled=False)
        self.report("native-tari/gateway-model-build.json","SCOPED_TARI_GATEWAY_MODEL_BUILD",offline_build="PASS",model_sha256="d"*64,server_sha256="e"*64)
        m="native-tari/model-runtime/"
        for name in ("image-id.txt","inference-image-id.txt","scan-image-id.txt"):
            self.raw(m+name,"sha256:"+"c"*64+"\n")
        self.report(m+"gateway-model-build.json","SCOPED_TARI_GATEWAY_MODEL_BUILD",offline_build="PASS",model_sha256="d"*64,server_sha256="e"*64)
        self.raw(m+"image-payload-sha256.txt","e"*64+"  /opt/llama-server\n"+"d"*64+"  /model.gguf\n")
        self.raw(m+"dpkg.tsv","libc6\t2.43-2ubuntu2.7\tinstalled\n")
        self.raw(m+"trivy.json",json.dumps({"Metadata":{"OS":{"Family":"ubuntu","Name":"26.04"}},"Results":[{"Class":"os-pkgs","Packages":[{"Name":"libc6","Version":"2.43","Release":"2ubuntu2.7"}]}]}))
        self.raw(m+"syft.json",json.dumps({"distro":{"id":"ubuntu","versionID":"26.04"},"artifacts":[{"name":"libc6","version":"2.43-2ubuntu2.7","type":"deb"}]}))
        self.raw(m+"grype.json",json.dumps({"matches":[]}))
        self.raw(m+"grype-db.json",json.dumps({"valid":True}))
        self.raw(m+"secret-count.json",json.dumps({"detected":0}))
        self.report(m+"inference.json","SCOPED_EXACT_MODEL_IMAGE_INFERENCE",startup="PASS",labels=["A","D","N"],request_latency_ms=[1300,1400,1500])
        from verify_tari_runtime_image import review as review_model
        self.raw(m+"report.json",json.dumps(review_model(self.root/m)))
        # Fabricated unit-test evidence only: no runtime execution is claimed.
        from voice_input import MODEL_SHA256,PHRASES,norm
        rows=[];fresh=[]
        for voice in ('en','en-us'):
            for i,phrase in enumerate(PHRASES):
                tool,text={0:('rooms.list_available','Room test zero one is available.'),1:('stays.list_due','The stay in room test zero two is past the scheduled end time.')}.get(i,('ABSTAIN','I cannot answer that request.'))
                fresh.append(dict(voice=voice,expected=phrase,actual=phrase,exact_match=True,audio_sha256='1'*64))
                rows.append(dict(voice=voice,input_phrase=norm(phrase),model_readback_latency_ms=1000,result=tool,text=text,output_transcript=text,output_exact_match=True,output_asr_model_sha256=MODEL_SHA256,output_asr_engine_sha256='2'*64,engine_sha256='3'*64,audio_sha256='4'*64,output_pcm_sha256='5'*64))
        speech=dict(classification='SCOPED_NATIVE_MODEL_SPEECH_NOT_RELEASE',actual_model_gateway='tari.interpret',input_exact_matches=16,output_exact_matches=16,read_admissions=4,unsupported_abstentions=12,silence_abstention=True,network_interfaces=['lo'],physical_audio='NOT_RUN',release_authorized=False,records=rows,fresh_asr_evidence=dict(exact_matches=16,model_sha256=MODEL_SHA256,engine_sha256='2'*64,silence_text='',records=fresh))
        gateway=records("UBUNTU_COMBINED_FIXTURE")
        gateway[1]['speech']=speech
        self.raw("native-tari/native/native-tari-gateway.json","\n".join(json.dumps(x) for x in gateway))
        self.raw("native-tari/native/native-speech-payload-sha256.txt",f"{'2'*64}  /opt/lifeline-voice/whisper-cli\n{MODEL_SHA256}  /opt/lifeline-voice/small.en.bin\n{'3'*64}  /usr/bin/espeak-ng\n{'6'*64}  /usr/bin/ffmpeg\n")
        self.report("native-tari/flow-exact-pair.json","SCOPED_EXACT_IMAGE_PAIR_FLOW_NOT_RELEASE",app_image_id=self.image,model_image_id="sha256:"+"c"*64,app_network="none",model_network="none",runtime_packages_reinstalled=False)
        self.report("native-tari/flow-session-report.json","SCOPED_FLOW_DAEMON_TENANT_SESSION_NOT_RELEASE",model_mode="local",actual_model_execution="PASS",daemon="PASS",two_tenant_partition="PASS",wrong_token_denied=True,anonymous_denied=True,restart_session_persistence="PASS",post_restart_turn="PASS",tenant_delete_isolation="PASS",external_network=False,tools_enabled=0,tools_executed=0,financial_mutations=0,native_frappe_site_integration="NOT_RUN",exact_final_app_image="NOT_RUN",model_sidecar_security="NOT_RUN")
        # Synthetic verifier fixtures only; not actual native runtime evidence.
        self.report("native-tari/native-flow-identity.json","SCOPED_EXACT_PAIR_NATIVE_FLOW_NOT_RELEASE",app_image_id=self.image,model_image_id="sha256:"+"c"*64,app_network="none",model_network="none",runtime_packages_reinstalled=False)
        self.report("native-tari/native-flow/native-flow-site.json","SCOPED_NATIVE_FRAPPE_FLOW_SITE_QUALIFICATION_NOT_RELEASE",
                    **{k:"PASS" for k in ("native_http_authentication","server_authoritative_tenants","two_native_sites","native_lifeline_site","peer_frappe_erpnext_site","actual_local_model","native_session_owner","restart_session_persistence","post_restart_turn","tenant_delete_isolation")},
                    anonymous_denied=True,wrong_site_credential_denied=True,same_site_other_user_denied=True,cross_site_session_denied=True,tools_enabled=0,tools_executed=0,financial_mutations=0,financial_fixture="COMMITTED_NATIVE_PAYMENT",financial_snapshot_before_sha256="a"*64,financial_snapshot_after_sha256="a"*64,external_network=False,scheduler_integration="NOT_RUN")
        self.manifest()
    def test_reimport_requires_attachment_recovery(self):
        from verify_combined_evidence import verify_archive_native
        with self.assertRaisesRegex(ValueError,"attachment recovery"):
            verify_archive_native(self.root,self.image)

    def test_reimport_native_full_scope(self):
        from verify_combined_evidence import verify_archive_native
        self.attachment_reports()
        result=verify_archive_native(self.root,self.image)
        self.assertEqual(result["attachment_restore"],"PASS")
        self.assertEqual(result["financial_print"],"PASS")
        self.assertFalse(result["release_authorized"])

    def test_reimport_rejects_missing_print_document(self):
        from verify_combined_evidence import verify_archive_native
        self.attachment_reports()
        name="native-financial/pdfkit-free-native-report.json"
        data=json.loads((self.root/name).read_text())
        del data["documents"]["attached_invoice"]
        self.raw(name,json.dumps(data))
        with self.assertRaisesRegex(ValueError,"Native document coverage"):
            verify_archive_native(self.root,self.image)

    def test_reimport_rejects_wrong_image(self):
        from verify_combined_evidence import verify_archive_native
        self.attachment_reports()
        with self.assertRaisesRegex(ValueError,"Reimport native image identity"):
            verify_archive_native(self.root,"sha256:"+"9"*64)

    def test_database_only_evidence_is_not_complete_recovery(self):
        with self.assertRaisesRegex(ValueError,"attachment recovery"):
            review(self.root)
    def attachment_reports(self):
        f="native-financial/"
        metadata={"ciphertext_sha256":"f"*64,"site_file_manifest_sha256":"1"*64,"site_file_count":2}
        self.report(f+"encrypted-attachments-backup.json","SYNTHETIC_EXACT_IMAGE_ATTACHMENT_BACKUP",tamper_rejected=True,key_published=False,archive_published=False,**metadata)
        self.report(f+"encrypted-attachments-restore.json","SYNTHETIC_EXACT_IMAGE_ATTACHMENT_RESTORE",fresh_destination=True,source_preserved=True,attachment_bytes="PASS",physical_host="NOT_RUN",**metadata)
        attachments=[{"private":False,"bytes":18,"sha256":"2"*64},{"private":True,"bytes":19,"sha256":"3"*64}]
        for name,phase in (("source-attachments.json","seed"),("restored-attachments.json","verify")):
            self.report(f+name,"SCOPED_NATIVE_RECOVERY_ATTACHMENTS",phase=phase,attachments=attachments,native_binding="PASS")
        self.manifest()
    def test_complete_attachment_evidence_admitted(self):
        self.attachment_reports()
        self.assertEqual(review(self.root)["same_image_attachment_restore"],"PASS")
    def test_missing_native_flow_site_rejects_cumulative_admission(self):
        self.attachment_reports()
        p=self.root/"native-tari/native-flow/native-flow-site.json"
        data=json.loads(p.read_text());data["native_http_authentication"]="NOT_RUN"
        self.raw("native-tari/native-flow/native-flow-site.json",json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Native Flow acceptance incomplete"):review(self.root)
    def test_missing_speech_blocks_cumulative_admission(self):
        self.attachment_reports()
        name="native-tari/image-identity.json"
        data=json.loads((self.root/name).read_text());data.pop("speech")
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"speech acceptance absent"):review(self.root)
    def test_changed_speech_meaning_blocks_cumulative_admission(self):
        self.attachment_reports()
        name="native-tari/native/native-tari-gateway.json"
        data=[json.loads(line) for line in (self.root/name).read_text().splitlines()]
        data[1]['speech']['records'][0]['output_transcript']='Room test zero two is available.'
        self.raw(name,"\n".join(json.dumps(x) for x in data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Spoken authoritative meaning"):review(self.root)
    def test_changed_archive_rejected(self):
        self.attachment_reports()
        name="native-financial/encrypted-attachments-restore.json"
        data=json.loads((self.root/name).read_text());data["ciphertext_sha256"]="0"*64
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"attachment recovery"):review(self.root)
    def test_missing_private_attachment_rejected(self):
        self.attachment_reports()
        for name in ("source-attachments.json","restored-attachments.json"):
            path="native-financial/"+name
            data=json.loads((self.root/path).read_text());data["attachments"].pop()
            self.raw(path,json.dumps(data))
        self.manifest()
        with self.assertRaisesRegex(ValueError,"attachment recovery"):review(self.root)
    def test_gateway_cannot_use_a_different_model_image(self):
        self.attachment_reports()
        name="native-tari/image-identity.json"
        data=json.loads((self.root/name).read_text());data["model_sidecar_image_id"]="sha256:"+"f"*64
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"gateway model security"):review(self.root)
    def test_model_high_finding_blocks_combined_admission(self):
        self.attachment_reports()
        name="native-tari/model-runtime/trivy.json"
        data=json.loads((self.root/name).read_text());data["Results"].append({"Vulnerabilities":[{"Severity":"HIGH"}]})
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"gateway model security"):review(self.root)

    def test_missing_flow_lifecycle_cannot_admit_package(self):
        self.attachment_reports()
        (self.root/"flow-lifecycle.json").unlink();self.manifest()
        with self.assertRaisesRegex(ValueError,"Flow lifecycle"):review(self.root)

    def test_flow_lifecycle_different_image_rejected(self):
        self.attachment_reports()
        name="flow-lifecycle-identity.json"
        data=json.loads((self.root/name).read_text());data["image_id"]="sha256:"+"b"*64
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Flow lifecycle"):review(self.root)

    def test_flow_lifecycle_failed_restart_rejected(self):
        self.attachment_reports()
        name="flow-lifecycle.json"
        data=json.loads((self.root/name).read_text());data["restart"]="FAIL"
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Flow lifecycle"):review(self.root)

    def test_flow_lifecycle_network_or_agent_execution_rejected(self):
        self.attachment_reports()
        name="flow-lifecycle.json"
        baseline=json.loads((self.root/name).read_text())
        for key,value in (("external_network",True),("agent_execution","PASS"),("unprovisioned_read_denied_statuses",[200,401,401])):
            with self.subTest(key=key):
                data={**baseline,key:value};self.raw(name,json.dumps(data));self.manifest()
                with self.assertRaisesRegex(ValueError,"Flow lifecycle"):review(self.root)

    def test_scheduler_missing_native_evidence_rejected(self):
        self.attachment_reports()
        (self.root/"native-scheduler/scheduler-restart.json").unlink();self.manifest()
        with self.assertRaisesRegex(ValueError,"Scheduler lifecycle"):review(self.root)

    def test_scheduler_wrong_image_rejected(self):
        self.attachment_reports()
        name="scheduler-runtime-result.json"
        data=json.loads((self.root/name).read_text());data["image_id"]="sha256:"+"b"*64
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Scheduler lifecycle"):review(self.root)

    def test_scheduler_mutation_and_duplicates_rejected(self):
        self.attachment_reports()
        name="native-scheduler/scheduler-restart.json"
        baseline=json.loads((self.root/name).read_text())
        for key,value in (("financial_mutations",1),("duplicate_alerts",1),("completed_jobs",1)):
            with self.subTest(key=key):
                self.raw(name,json.dumps({**baseline,key:value}));self.manifest()
                with self.assertRaisesRegex(ValueError,"Scheduler lifecycle"):review(self.root)

    def test_scheduler_shutdown_and_worker_exit_required(self):
        self.attachment_reports()
        name="native-scheduler/scheduler-final-stop.json"
        data=json.loads((self.root/name).read_text());data["scheduler_lock_released"]=False
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Scheduler lifecycle"):review(self.root)

    def test_remaining_pdfkit_blocks_combined_admission(self):
        self.attachment_reports()
        path="runtime-image/python-inventory.json"
        row=json.loads((self.root/path).read_text())
        row["pdfkit"]="1.0.0"
        self.raw(path,json.dumps(row));self.manifest()
        with self.assertRaisesRegex(ValueError,"PDFKit package retirement"):
            review(self.root)

    def test_pdfkit_native_document_coverage_required(self):
        self.attachment_reports()
        path="native-financial/pdfkit-free-native-report.json"
        row=json.loads((self.root/path).read_text())
        del row["documents"]["folio"]
        self.raw(path,json.dumps(row));self.manifest()
        with self.assertRaisesRegex(ValueError,"Native document coverage"):
            review(self.root)

    def test_pdfkit_financial_mutation_denied(self):
        self.attachment_reports()
        path="native-financial/pdfkit-free-native-report.json"
        row=json.loads((self.root/path).read_text())
        row["financial_mutations"]=1
        self.raw(path,json.dumps(row));self.manifest()
        with self.assertRaisesRegex(ValueError,"Native renderer isolation"):
            review(self.root)

    def test_missing_native_banking_evidence_rejected(self):
        self.attachment_reports()
        name="banking-runtime-result.json"
        data=json.loads((self.root/name).read_text())
        data["image_id"]="sha256:"+"0"*64
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Native banking image identity"):
            review(self.root)

    def test_native_banking_manager_oracle_must_remain_denied(self):
        self.attachment_reports()
        name="native-banking/native-banking-reconciliation.json"
        data=json.loads((self.root/name).read_text())
        data["operator_oracle_manager_denied"]=False
        self.raw(name,json.dumps(data));self.manifest()
        with self.assertRaisesRegex(ValueError,"Native banking authority"):
            review(self.root)

    def test_reimport_native_banking_duplicates_rejected(self):
        from verify_combined_evidence import verify_archive_native
        self.attachment_reports()
        name="native-banking/native-banking-reconciliation.json"
        data=json.loads((self.root/name).read_text())
        data["duplicate_financial_records"]=1
        self.raw(name,json.dumps(data))
        with self.assertRaisesRegex(ValueError,"Native banking duplicate"):
            verify_archive_native(self.root,self.image)

    def test_reimport_pair_checks_restored_model_and_browser_identity(self):
        from verify_combined_evidence import verify_archive_pair
        self.attachment_reports()
        model="sha256:"+"c"*64
        payload=(self.root/"native-tari/model-runtime/image-payload-sha256.txt").read_text()
        self.raw("native-tari/reimport-model-payload.txt",payload)
        self.assertEqual(verify_archive_pair(self.root,self.image,model)["tari_gateway"],"PASS")
        with self.assertRaisesRegex(ValueError,"Reimport Tari model identity"):
            verify_archive_pair(self.root,self.image,"sha256:"+"f"*64)
        self.raw("native-tari/reimport-model-payload.txt","changed")
        with self.assertRaisesRegex(ValueError,"Reimport Tari payload"):
            verify_archive_pair(self.root,self.image,model)
        self.raw("native-tari/reimport-model-payload.txt",payload)
        self.raw("native-browser/browser-image-id.txt","sha256:"+"f"*64)
        with self.assertRaisesRegex(ValueError,"Native browser image identity"):
            verify_archive_pair(self.root,self.image,model)

    def test_reimport_pair_requires_flow_lifecycle(self):
        from verify_combined_evidence import verify_archive_pair
        self.attachment_reports()
        (self.root/"flow-lifecycle.json").unlink()
        with self.assertRaisesRegex(ValueError,"Flow lifecycle"):
            verify_archive_pair(self.root,self.image,"sha256:"+"c"*64)

    def test_browser_banking_readback_required(self):
        from verify_combined_evidence import verify_native_browser
        for field,value in (("banking_browser","NOT_RUN"),("banking_reload","FAIL")):
            with self.subTest(field=field):
                name="native-browser/browser-result.json"
                original=json.loads((self.root/name).read_text())
                changed=[dict(row,**{field:value}) for row in original]
                self.raw(name,json.dumps(changed))
                with self.assertRaisesRegex(ValueError,"Banking browser"):
                    verify_native_browser(self.root,self.image)
                self.raw(name,json.dumps(original))
        for field,value in (("banking_statement_unchanged",False),("banking_statement_minor","999"),("banking_financial_mutations",1),("shift_reconciliation",{"state":"CLOSED","counted_minor":"2500","expected_minor":"2500","difference_minor":"0","ledger_difference_minor":"1"})):
            with self.subTest(field=field):
                name="native-browser/browser-readback.json"
                original=json.loads((self.root/name).read_text())
                self.raw(name,json.dumps(dict(original,**{field:value})))
                with self.assertRaisesRegex(ValueError,"Banking browser"):
                    verify_native_browser(self.root,self.image)
                self.raw(name,json.dumps(original))
