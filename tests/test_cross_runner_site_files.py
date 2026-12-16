"""Contract for bounded, exact synthetic site attachment restoration."""
import pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from cross_runner_site_files import snapshot,restore,verify

class SiteFiles(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=pathlib.Path(tmp.name)
        self.source=self.root/"source";self.target=self.root/"target"
        for root in (self.source,self.target):
            for name in ("public/files","private/files"):(root/name).mkdir(parents=True)
        (self.source/"public/files/public.txt").write_bytes(b"synthetic public")
        (self.source/"private/files/private.txt").write_bytes(b"synthetic private")
    def test_exact_public_private_bytes(self):
        rows=snapshot(self.source)
        self.assertEqual(len(rows),2)
        restore(self.target,rows)
        self.assertEqual(verify(self.target,rows),2)
        self.assertEqual((self.target/"private/files/private.txt").read_bytes(),b"synthetic private")
    def test_changed_bytes_denied(self):
        rows=snapshot(self.source);rows[0]["sha256"]="0"*64
        with self.assertRaises(ValueError):restore(self.target,rows)
        self.assertEqual(list((self.target/"public/files").iterdir()),[])
        self.assertEqual(list((self.target/"private/files").iterdir()),[])
    def test_existing_target_not_overwritten(self):
        (self.target/"public/files/public.txt").write_bytes(b"existing")
        with self.assertRaises(ValueError):restore(self.target,snapshot(self.source))
        self.assertEqual((self.target/"public/files/public.txt").read_bytes(),b"existing")
    def test_symlink_rejected(self):
        (self.source/"private/files/link").symlink_to(self.source/"public/files/public.txt")
        with self.assertRaises(ValueError):snapshot(self.source)
    def test_unapproved_path_rejected(self):
        rows=snapshot(self.source);rows[0]["path"]="../outside"
        with self.assertRaises(ValueError):restore(self.target,rows)
        self.assertFalse((self.root/"outside").exists())
