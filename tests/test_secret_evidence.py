import copy,importlib.util,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("redact_secret_evidence",ROOT/"ci/redact_secret_evidence.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
class SecretEvidence(unittest.TestCase):
    def test_preserve_all_findings_and_vulnerabilities(self):
        fixture={"Results":[{"Target":"synthetic","Vulnerabilities":[{"VulnerabilityID":"SYNTH-TEST","Severity":"HIGH"}],"Secrets":[{"RuleID":"test-rule","Severity":"HIGH","StartLine":12,"Match":"synthetic-example-never-export","Code":{"Lines":[{"Content":"synthetic-example-never-export"}]}}]}]}
        clean,count=mod.sanitize(copy.deepcopy(fixture))
        self.assertEqual(count,1)
        self.assertEqual(clean["Results"][0]["Vulnerabilities"],fixture["Results"][0]["Vulnerabilities"])
        self.assertEqual(clean["Results"][0]["Secrets"][0]["RuleID"],"test-rule")
        self.assertNotIn("synthetic-example-never-export",str(clean))
    def test_zero_findings(self):
        clean,count=mod.sanitize({"Results":[{"Target":"empty","Secrets":[]}]})
        self.assertEqual(count,0)
    def test_malformed_fails_closed(self):
        for fixture in ({},{"Results":[{"Secrets":"invalid"}]},{"Results":[{"Secrets":[None]}]}):
            with self.assertRaises(ValueError):mod.sanitize(fixture)
