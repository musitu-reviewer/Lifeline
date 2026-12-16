import hashlib,json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from collect_release_dossier import inventory,one
class DossierManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.file=self.root/"report.json";self.file.write_text("{}")
        self.digest=hashlib.sha256(self.file.read_bytes()).hexdigest()
        self.manifest=self.root/"SHA256SUMS";self.manifest.write_text(self.digest+"  ./report.json\n")
    def test_manifest_exact(self):
        self.assertEqual(inventory(self.root),{"report.json":self.digest})
    def test_changed_bytes_rejected(self):
        self.file.write_text("[]")
        with self.assertRaises(ValueError):inventory(self.root)
    def test_unlisted_file_rejected(self):
        (self.root/"extra").write_text("not inventoried")
        with self.assertRaises(ValueError):inventory(self.root)
    def test_duplicate_entry_rejected(self):
        self.manifest.write_text(self.manifest.read_text()*2)
        with self.assertRaises(ValueError):inventory(self.root)
    def test_path_escape_rejected(self):
        self.manifest.write_text(self.digest+"  ../report.json\n")
        with self.assertRaises(ValueError):inventory(self.root)
    def test_release_claim_and_duplicate_report_rejected(self):
        report={"classification":"SCOPED","release_authorized":False}
        self.assertEqual(one([report],"SCOPED"),report)
        with self.assertRaises(ValueError):one([report,report],"SCOPED")
        with self.assertRaises(ValueError):one([dict(report,release_authorized=True)],"SCOPED")
