"""Exact retained pair recovery cannot masquerade as publisher or production qualification."""
import unittest
from github_qualification_context import native_runtime
try:
    from exact_pair_recovery import reconcile
except ImportError:
    reconcile=None

APP="sha256:"+"a"*64
MODEL="sha256:"+"b"*64
SNAP="c"*64
PACKAGE="d"*64
class ExactPairRecovery(unittest.TestCase):
    def test_exact_recovery_context_only(self):
        env={"CI":"true","GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":"musitu-reviewer/Lifeline","GITHUB_REPOSITORY_ID":"1498891738","GITHUB_REF":"refs/heads/qualification/phase1-exact-pair-cross-runner-20261218","GITHUB_WORKFLOW":"Hospitality V4 retained exact pair separate runner recovery","GITHUB_JOB":"exact_native_recovery","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_EVENT_NAME":"push","GITHUB_SHA":"a"*64,"GITHUB_RUN_ID":"123","GITHUB_RUN_ATTEMPT":"1","LIFELINE_RUNTIME_MODE":"ubuntu-combined","LIFELINE_RECOVERY_ROLE":"source","LIFELINE_QUALIFICATION_MODE":"cross-runner-source"}
        self.assertEqual(native_runtime(env),"/work/bench")
        for key,value in (("GITHUB_REF","refs/heads/main"),("GITHUB_JOB","exact_python_install"),("GITHUB_WORKFLOW","other"),("LIFELINE_RECOVERY_ROLE","recipient"),("LIFELINE_RUNTIME_MODE","publisher"),("GITHUB_EVENT_NAME","pull_request"),("RUNNER_ENVIRONMENT","self-hosted"),("GITHUB_REPOSITORY_ID","0")):
            with self.subTest(key=key),self.assertRaises(ValueError):native_runtime(dict(env,**{key:value}))
    def test_exact_pair_recovery_requires_both_distinct_actual_runs(self):
        self.assertTrue(callable(reconcile),"Exact pair recovery evidence reconciliation absent")
        summary={"classification":"SCOPED_SEPARATE_HOSTED_RUNNER_DATABASE_RESTORE","native_financial_readback":"PASS","synthetic_attachment_tree_restore":"PASS","separate_runner_fingerprints":True,"recipient_key_transfer":False,"destination_replays":100,"duplicates":0,"source_job":1,"recipient_job":2,"release_authorized":False}
        receipt={"app_image_id":APP,"model_image_id":MODEL,"snapshot_id":SNAP,"package_sha256":PACKAGE,"release_authorized":False}
        def phase(role,job):
            return dict(receipt,classification="SCOPED_EXACT_PAIR_CROSS_RUNNER_PHASE",role=role,job_id=job,runner_fingerprint=str(job)*64,archive_identity="PASS",original_images_absent_before_load=True,app_container_id=str(job+2)*64,model_container_id=str(job+4)*64,network="none",runtime_packages_reinstalled=False,model_inference="PASS")
        source=phase("source",1);recipient=phase("recipient",2)
        result=reconcile(receipt,summary,source,recipient)
        self.assertEqual(result["independent_exact_runtime_financial_recovery"],"PASS_SCOPED")
        self.assertFalse(result["release_authorized"])
        for key,value in (("model_image_id","sha256:"+"e"*64),("runner_fingerprint",source["runner_fingerprint"]),("runtime_packages_reinstalled",True),("model_inference","NOT_RUN"),("archive_identity","NOT_RUN"),("job_id",1)):
            with self.subTest(key=key),self.assertRaises(ValueError):reconcile(receipt,summary,source,dict(recipient,**{key:value}))
if __name__=="__main__":unittest.main()
