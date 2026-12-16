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
