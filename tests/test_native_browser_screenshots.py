"""Regression tests for bounded, synthetic-only screenshot evidence."""
import base64,hashlib,json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
import native_browser_acceptance as browser

# A valid 1x1 PNG is a test-boundary fixture, not a real screenshot.
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a9ZsAAAAASUVORK5CYII=")
class Driver:
    current_url="https://lifeline-v4.test:18080/app/lifeline-reception"
    def __init__(self,admitted=True):
        self.admitted=admitted
        self.calls=0
    def execute_script(self,script):
        return self.admitted
    def get_screenshot_as_png(self):
        self.calls+=1
        return PNG

class ScreenshotEvidenceTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=pathlib.Path(t.name)
    def capture(self,driver,label):
        fn=getattr(browser,"capture_synthetic_view",None)
        self.assertTrue(callable(fn),"Native browser has no bounded screenshot evidence capture")
        return fn(driver,self.root,label)
    def test_actual_png_bytes_and_hash_preserved(self):
        d=Driver()
        row=self.capture(d,"01-room-board")
        self.assertEqual(d.calls,1)
        self.assertEqual((self.root/"01-room-board.png").read_bytes(),PNG)
        self.assertEqual(row,{"file":"01-room-board.png","sha256":hashlib.sha256(PNG).hexdigest(),"bytes":len(PNG)})
    def test_non_synthetic_page_not_captured(self):
        d=Driver(False)
        with self.assertRaises(ValueError):self.capture(d,"01-room-board")
        self.assertEqual(d.calls,0)
        self.assertEqual(list(self.root.iterdir()),[])
    def test_external_page_not_captured(self):
        d=Driver();d.current_url="https://external.example.test/app"
        with self.assertRaises(ValueError):self.capture(d,"01-room-board")
        self.assertEqual(d.calls,0)
    def test_unapproved_filename_not_captured(self):
        d=Driver()
        with self.assertRaises(ValueError):self.capture(d,"../credential")
        self.assertEqual(d.calls,0)
    def test_existing_capture_is_not_overwritten(self):
        d=Driver();p=self.root/"01-room-board.png";p.write_bytes(b"original")
        with self.assertRaises((ValueError,FileExistsError)):self.capture(d,"01-room-board")
        self.assertEqual(p.read_bytes(),b"original")
