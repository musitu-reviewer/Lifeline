import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ci'))
from github_qualification_context import validate,native_runtime

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.env={'CI':'true','GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'musitu-reviewer/Lifeline','GITHUB_REF':'refs/heads/integration/hospitality-v4-github-20261216','GITHUB_EVENT_NAME':'push','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_SHA':'a'*40,'GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'1','GITHUB_JOB':'native_erpnext_baseline'}
    def test_exact_context(self):
        self.assertEqual(validate(self.env,'native_erpnext_baseline')['commit'], 'a'*40)
    def test_wrong_context_rejected(self):
        for key,value in [('GITHUB_REPOSITORY','other/Lifeline'),('GITHUB_REF','refs/heads/main'),('GITHUB_EVENT_NAME','pull_request'),('RUNNER_ENVIRONMENT','self-hosted'),('GITHUB_SHA','not-sha'),('GITHUB_RUN_ID','0'),('GITHUB_RUN_ATTEMPT','0'),('GITHUB_JOB','other'),('GITHUB_ACTIONS','false'),('CI','false')]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError): validate(dict(self.env,**{key:value}),'native_erpnext_baseline')
    def test_manual_dispatch_accepted(self):
        self.assertEqual(validate(dict(self.env,GITHUB_EVENT_NAME='workflow_dispatch'),'native_erpnext_baseline')['run_id'],'123')
    def test_missing_expected_job_rejected(self):
        with self.assertRaises(ValueError):validate(self.env,'unknown')
    def test_native_combined_context_requires_exact_workflow(self):
        env=dict(self.env,LIFELINE_RUNTIME_MODE='ubuntu-combined',GITHUB_JOB='exact_python_install',GITHUB_REPOSITORY_ID='1498891738',GITHUB_WORKFLOW='Hospitality V4 Ubuntu patched service image integration')
        self.assertEqual(native_runtime(env),'/work/bench')
        self.assertEqual(native_runtime(self.env),'/home/frappe/frappe-bench')
        for key,value in [('GITHUB_WORKFLOW','other'),('GITHUB_REPOSITORY_ID','wrong'),('GITHUB_JOB','native_erpnext_baseline'),('RUNNER_ENVIRONMENT','self-hosted'),('LIFELINE_RUNTIME_MODE','other')]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):native_runtime(dict(env,**{key:value}))

    def test_scoped_native_master_probe_requires_exact_context(self):
        env=dict(self.env,GITHUB_REF='refs/heads/qualification/phase1-native-master-actual-20261218',GITHUB_REPOSITORY_ID='1498891738',GITHUB_WORKFLOW='Hospitality V4 native master compatibility rehearsal',GITHUB_JOB='native_master_readback',LIFELINE_RUNTIME_MODE='publisher',LIFELINE_QUALIFICATION_MODE='native-master-readback')
        self.assertEqual(native_runtime(env),'/home/frappe/frappe-bench')
        for key,value in [('GITHUB_REF','refs/heads/main'),('GITHUB_WORKFLOW','other'),('GITHUB_JOB','exact_python_install'),('LIFELINE_QUALIFICATION_MODE','financial'),('LIFELINE_RUNTIME_MODE','ubuntu-combined'),('RUNNER_ENVIRONMENT','self-hosted'),('GITHUB_EVENT_NAME','pull_request'),('GITHUB_REPOSITORY_ID','wrong')]:
            with self.subTest(key=key),self.assertRaises(ValueError):native_runtime(dict(env,**{key:value}))
