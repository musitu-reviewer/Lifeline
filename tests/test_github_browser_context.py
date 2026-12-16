"""Admission regression for the existing synthetic browser context guard."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci"))
from github_browser_context import validate

class BrowserContextTests(unittest.TestCase):
    def setUp(self):
        self.publisher={"CI":"true","GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":"musitu-reviewer/Lifeline",
                        "GITHUB_REPOSITORY_ID":"1498891738",
                        "GITHUB_REF":"refs/heads/integration/hospitality-v4-github-20261216",
                        "RUNNER_ENVIRONMENT":"github-hosted","GITHUB_JOB":"native_browser_acceptance",
                        "GITHUB_EVENT_NAME":"push","GITHUB_SHA":"a"*40,"GITHUB_RUN_ID":"123","GITHUB_RUN_ATTEMPT":"1"}
        self.combined=dict(self.publisher,LIFELINE_RUNTIME_MODE="ubuntu-combined",
                           GITHUB_JOB="exact_python_install",
                           GITHUB_WORKFLOW="Hospitality V4 Ubuntu patched service image integration")

    def test_publisher_scope_unchanged(self):
        result=validate(self.publisher)
        self.assertEqual(result["runtime_mode"],"publisher")
        self.assertFalse(result["release_authorized"])

    def test_combined_scope_requires_exact_identity(self):
        result=validate(self.combined)
        self.assertEqual(result["runtime_mode"],"ubuntu-combined")
        self.assertEqual(result["commit"],self.combined["GITHUB_SHA"])
        self.assertEqual(result["run_id"],self.combined["GITHUB_RUN_ID"])
        self.assertFalse(result["release_authorized"])

    def test_combined_context_fails_closed(self):
        for key,value in (("GITHUB_REPOSITORY","other/Lifeline"),("GITHUB_REPOSITORY_ID","0"),
                          ("GITHUB_REF","refs/heads/main"),("RUNNER_ENVIRONMENT","self-hosted"),
                          ("GITHUB_JOB","native_browser_acceptance"),("GITHUB_WORKFLOW","other"),
                          ("GITHUB_EVENT_NAME","pull_request"),("GITHUB_SHA","invalid"),
                          ("GITHUB_RUN_ID","0"),("GITHUB_RUN_ATTEMPT","0"),
                          ("CI","false"),("GITHUB_ACTIONS","false"),("LIFELINE_RUNTIME_MODE","other")):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):validate(dict(self.combined,**{key:value}))
        for key in ("GITHUB_WORKFLOW","GITHUB_REPOSITORY_ID","GITHUB_SHA","GITHUB_RUN_ID"):
            with self.subTest(missing=key):
                env=dict(self.combined);del env[key]
                with self.assertRaises(ValueError):validate(env)

    def test_modes_cannot_use_each_others_job(self):
        with self.assertRaises(ValueError):
            validate(dict(self.publisher,GITHUB_JOB="exact_python_install"))
        with self.assertRaises(ValueError):
            validate(dict(self.combined,LIFELINE_RUNTIME_MODE="publisher"))
