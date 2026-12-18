"""Full runtime rollback admission must not promote wheel-only or same-image rehearsals."""
import copy
import unittest
try:
    from full_runtime_rollback_gate import verify
except ImportError:
    verify=None

def receipt(app,model,commit,snapshot):
    return {"classification":"SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_NOT_RELEASE",
            "source_commit":commit*64,"source_run":"123","snapshot_id":snapshot*64,
            "package_sha256":commit*64,"package_bytes":500,
            "app_image_id":"sha256:"+app*64,"model_image_id":"sha256:"+model*64,
            "archive_files":{"runtime-image.tar.gz":{"sha256":app*64,"bytes":200},
                             "tari-image.tar.gz":{"sha256":model*64,"bytes":200}},
            "encrypted_backup":"PASS","remote_archive_readback":"NOT_RUN","release_authorized":False}
def acceptance(r):
    return {"classification":"SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE",
            "source_commit":r["source_commit"],"image_id":r["app_image_id"],
            "model_image_id":r["model_image_id"],"archive_sha256":r["archive_files"]["runtime-image.tar.gz"]["sha256"],
            "archive_bytes":200,"model_archive_sha256":r["archive_files"]["tari-image.tar.gz"]["sha256"],
            "model_archive_bytes":200,"archive_integrity":"PASS","archive_config_and_layer_identity":"PASS",
            "same_daemon_reimport":"PASS","original_image_registration_absent_before_load":True,
            "reimport_financial_requests":400,"fresh_synthetic_native_installation":"PASS",
            "reimport_database_restore":"PASS","reimport_attachment_restore":"PASS","reimport_browser":"PASS",
            "reimport_banking":"PASS","reimport_financial_print":"PASS","reimport_scheduler_lifecycle":"PASS",
            "reimport_flow_daemon":"PASS","reimport_flow_local_sessions":"PASS_SCOPED_EXACT_PAIR",
            "reimport_native_flow_site":"PASS_SCOPED_EXACT_PAIR","reimport_tari_gateway":"PASS",
            "reimport_tari_speech":"PASS_SCOPED_EXACT_PAIR","model_payload_readback":"PASS",
            "model_offline_inference":"PASS","offline_nonroot_smoke":"PASS",
            "release_authorized":False}
def recovery(r):
    return {"classification":"SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_RESTORED_NOT_RELEASE",
            **{k:r[k] for k in ("snapshot_id","package_sha256","package_bytes","app_image_id","model_image_id")},
            "archive_identity":"PASS","source_inputs_required":False,"runtime_reimport":"NOT_RUN",
            "release_authorized":False}
def phase(r,container):
    return {"app_image_id":r["app_image_id"],"model_image_id":r["model_image_id"],
            "app_container_id":container*64,"model_container_id":("9" if container!="9" else "8")*64,
            "runtime_packages_reinstalled":False,"network":"none","native_ledger_sha256":"e"*64,
            "attachment_manifest_sha256":"f"*64,"identical_replays":100,"duplicate_records":0,
            "shift_difference_minor":"0","model_inference":"PASS","release_authorized":False}
def scenario(prior,target,name,code,idx):
    phases={"prior":phase(prior,str(idx)),"target":phase(target,str(idx+1)),"rollback":phase(prior,str(idx+2))}
    for i,p in enumerate(phases.values()):
        p["app_container_id"]=str(idx*10+i).zfill(64)
        p["model_container_id"]=str(idx*10+i+100).zfill(64)
    return {"classification":"SCOPED_NATIVE_FULL_RUNTIME_TRANSITION_NOT_RELEASE","scenario":name,
            "prior_snapshot_id":prior["snapshot_id"],"target_snapshot_id":target["snapshot_id"],
            "prior_package_sha256":prior["package_sha256"],"target_package_sha256":target["package_sha256"],
            "migration":"PASS","upgrade_exit":code,"controlled_failure":code==86,"interrupted":code==143,
            "interrupted_worker_exit":143 if code==143 else None,
            "encrypted_pre_upgrade_backup_sha256":str(idx)*64,
            "target_restored_backup_sha256":str(idx)*64,"rollback_restored_backup_sha256":str(idx)*64,
            "rollback_fresh_schema":True,"target_fresh_schema":True,"source_preserved_offline":True,
            "phases":phases,"release_authorized":False}

class FullRuntimeRollback(unittest.TestCase):
    def setUp(self):
        self.p=receipt("a","b","c","d")
        self.t=receipt("1","b","2","3")
        self.inputs=[self.p,acceptance(self.p),recovery(self.p),self.t,acceptance(self.t),recovery(self.t),
                     [scenario(self.p,self.t,n,c,i) for n,c,i in (("success",0,1),("failed-post-migration",86,4),("interrupted-post-migration",143,7))]]
    def test_distinct_complete_pairs_all_three_scenarios(self):
        self.assertTrue(callable(verify),"Full runtime rollback evidence contract absent")
        out=verify(*self.inputs)
        self.assertEqual(out["full_runtime_rollback"],"PASS_SCOPED")
        self.assertEqual(out["scenarios"],3)
        self.assertEqual(out["financial_replays"],900)
        self.assertFalse(out["release_authorized"])
    def test_local_encrypted_target_does_not_require_second_b2_upload(self):
        q=copy.deepcopy(self.inputs)
        q[3].update(classification="SCOPED_ENCRYPTED_RUNTIME_PAIR_RETENTION_NOT_RELEASE",encrypted_snapshot_readback="PASS",restored_archive_bytes="PASS",permanent_offsite_retention="NOT_ESTABLISHED")
        q[5].update(classification="SCOPED_RETAINED_RUNTIME_PAIR_RECOVERY_NOT_RELEASE",restored_archive_bytes="PASS",independent_host="NOT_ESTABLISHED")
        out=verify(*q)
        self.assertEqual(out["full_runtime_rollback"],"PASS_SCOPED")
        self.assertEqual(out["target_custody"],"LOCAL_ENCRYPTED_REHEARSAL_ONLY")
        q[5]["restored_archive_bytes"]="NOT_RUN"
        with self.assertRaises(ValueError):verify(*q)
    def test_wheel_only_same_image_or_divergent_finance_rejected(self):
        self.assertTrue(callable(verify),"Full runtime rollback evidence contract absent")
        for case in ("wheel","same","ledger","attachment","missing","reinstall","not_restored","container_reused","wrong_backup","natural_failure"):
            with self.subTest(case=case):
                q=copy.deepcopy(self.inputs)
                if case=="wheel": q[6][0]["classification"]="SCOPED_NATIVE_APPLICATION_UPGRADE_ROLLBACK"
                elif case=="same":q[3]["app_image_id"]=q[0]["app_image_id"]
                elif case=="ledger":q[6][1]["phases"]["rollback"]["native_ledger_sha256"]="0"*64
                elif case=="attachment":q[6][1]["phases"]["rollback"]["attachment_manifest_sha256"]="0"*64
                elif case=="missing":q[6].pop()
                elif case=="reinstall":q[6][0]["phases"]["target"]["runtime_packages_reinstalled"]=True
                elif case=="not_restored":q[2]["archive_identity"]="NOT_RUN"
                elif case=="container_reused":q[6][0]["phases"]["rollback"]["app_container_id"]=q[6][0]["phases"]["prior"]["app_container_id"]
                elif case=="wrong_backup":q[6][1]["rollback_restored_backup_sha256"]="0"*64
                elif case=="natural_failure":q[6][1]["controlled_failure"]=False
                with self.assertRaises(ValueError):verify(*q)
if __name__=="__main__":unittest.main()
