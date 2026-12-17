import json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from verify_combined_evidence import bind_image

class CombinedEvidenceBindingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=pathlib.Path(tmp.name);self.image="sha256:"+"a"*64
        for name in ("combined-image-id.txt","runtime-image/image-id.txt","native-browser/browser-image-id.txt"):
            p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(self.image+"\n")
        self.native={"classification":"EXACT_COMBINED_IMAGE_NATIVE_FINANCIAL_QUALIFICATION",
                     "release_authorized":False,"image_id":self.image,"native_exit":0,
                     "network":"none","runtime_packages_reinstalled":False}
        self.write_native()
    def write_native(self):
        (self.root/"native-runtime-result.json").write_text(json.dumps(self.native))
    def test_exact_same_image(self):
        self.assertEqual(bind_image(self.root),self.image)
    def test_different_browser_image_rejected(self):
        (self.root/"native-browser/browser-image-id.txt").write_text("sha256:"+"b"*64)
        with self.assertRaises(ValueError):bind_image(self.root)
    def test_failed_financial_exit_rejected(self):
        self.native["native_exit"]=1;self.write_native()
        with self.assertRaises(ValueError):bind_image(self.root)
    def test_reinstalled_runtime_rejected(self):
        self.native["runtime_packages_reinstalled"]=True;self.write_native()
        with self.assertRaises(ValueError):bind_image(self.root)
    def test_no_release_claim(self):
        self.native["release_authorized"]=True;self.write_native()
        with self.assertRaises(ValueError):bind_image(self.root)


class CombinedDistinctPaymentEvidenceTests(unittest.TestCase):
    def rows(self):
        return [
            {"classification":"NATIVE_DISTINCT_FIRST_WAVE","workers":100,
             "acknowledged":100,"errors":{},"release_authorized":False},
            {"classification":"SCOPED_NATIVE_DISTINCT_PARTIAL_PAYMENT_WAVE",
             "first_attempts":100,"distinct_commands":10,"copies_per_command":10,
             "acknowledged":100,"distinct_connections":100,"parallel_replays":100,
             "replay_connections":100,"committed_delta":{"Payment Entry":10,"GL Entry":20,
             "Payment Ledger Entry":10,"Lifeline Command":10,"Lifeline Receipt Intent":10,
             "Lifeline Shift Payment":10},"outstanding_minor":"0","shift_expected_minor":"5500",
             "shift_difference_minor":"0","duplicate_records":0,"release_authorized":False}
        ]
    def test_distinct_payment_acceptance(self):
        from verify_combined_evidence import verify_distinct_payments
        self.assertEqual(verify_distinct_payments(self.rows())["distinct_commands"],10)
    def test_missing_distinct_wave_rejected(self):
        from verify_combined_evidence import verify_distinct_payments
        with self.assertRaises(ValueError):verify_distinct_payments(self.rows()[:1])
    def test_errors_rejected(self):
        from verify_combined_evidence import verify_distinct_payments
        rows=self.rows();rows[0]["errors"]={"error":1}
        with self.assertRaises(ValueError):verify_distinct_payments(rows)
    def test_duplicate_postings_rejected(self):
        from verify_combined_evidence import verify_distinct_payments
        rows=self.rows();rows[1]["committed_delta"]["Payment Entry"]=11
        with self.assertRaises(ValueError):verify_distinct_payments(rows)
    def test_replay_connection_count_rejected(self):
        from verify_combined_evidence import verify_distinct_payments
        rows=self.rows();rows[1]["replay_connections"]=99
        with self.assertRaises(ValueError):verify_distinct_payments(rows)
    def test_shift_discrepancy_rejected(self):
        from verify_combined_evidence import verify_distinct_payments
        rows=self.rows();rows[1]["shift_difference_minor"]="1"
        with self.assertRaises(ValueError):verify_distinct_payments(rows)
