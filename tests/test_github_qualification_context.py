import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ci'))
from github_qualification_context import validate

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
