import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ci'))
from github_qualification_context import validate,native_runtime

class VoiceContext(unittest.TestCase):
    def setUp(self):
        self.env={'CI':'true','GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'musitu-reviewer/Lifeline','GITHUB_REPOSITORY_ID':'1498891738','GITHUB_REF':'refs/heads/qualification/tari-voice-read-admission-20261217','GITHUB_WORKFLOW':'Hospitality V4 scoped native voice transcript readback','GITHUB_JOB':'native_voice_readback','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_EVENT_NAME':'push','GITHUB_SHA':'a'*64,'GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'1'}
    def test_dedicated_voice_fixture_admitted(self):
        try:
            actual=native_runtime(self.env)
        except ValueError as exc:
            self.fail(str(exc))
        self.assertEqual(actual,'/home/frappe/frappe-bench')
    def test_voice_not_admitted_to_existing_integration_gate(self):
        with self.assertRaises(ValueError):
            validate(self.env,'native_erpnext_baseline')
    def test_voice_fixture_rejects_other_contexts(self):
        for key,value in [('GITHUB_REPOSITORY','other/Lifeline'),('GITHUB_REPOSITORY_ID','0'),('GITHUB_REF','refs/heads/main'),('GITHUB_WORKFLOW','other'),('GITHUB_JOB','other'),('RUNNER_ENVIRONMENT','self-hosted'),('GITHUB_EVENT_NAME','pull_request'),('GITHUB_SHA','bad'),('GITHUB_RUN_ID','0'),('GITHUB_RUN_ATTEMPT','0'),('LIFELINE_RUNTIME_MODE','ubuntu-combined'),('CI','false'),('GITHUB_ACTIONS','false')]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    native_runtime(dict(self.env,**{key:value}))
