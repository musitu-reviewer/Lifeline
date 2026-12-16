import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci"))
from runtime_license_inventory import classify,summarize
class LicenseReviewTests(unittest.TestCase):
    def test_missing_and_unknown_never_clear(self):
        for licenses in ([],[{"value":"NOASSERTION"}],[{"value":"MIT"},{"value":"UNKNOWN"}]):
            self.assertEqual(classify({"licenses":licenses})[1],"DECLARATION_MISSING_OR_INCOMPLETE")
    def test_reciprocal_and_custom_stay_open(self):
        self.assertEqual(classify({"licenses":[{"spdxExpression":"MIT OR GPL-3.0-only"}]})[1],"RECIPROCAL_TERMS_REVIEW_REQUIRED")
        self.assertEqual(classify({"licenses":["LicenseRef-Custom"]})[1],"OTHER_OR_CUSTOM_TERMS_REVIEW_REQUIRED")
    def test_permissive_declaration_not_clearance(self):
        r=summarize({"artifacts":[{"name":"synthetic","version":"1","type":"python","licenses":[{"value":"MIT"}]}]})
        self.assertEqual(r["package_records"],1)
        self.assertFalse(r["redistribution_approved"]);self.assertFalse(r["release_authorized"])
        self.assertEqual(r["packages"][0]["review_status"],"COMMON_PERMISSIVE_DECLARATION_NOTICE_REVIEW_REQUIRED")
    def test_empty_and_malformed_sbom_rejected(self):
        for x in ({},{"artifacts":[]},{"artifacts":[{"name":"x"}]}):
            with self.assertRaises(ValueError):summarize(x)
