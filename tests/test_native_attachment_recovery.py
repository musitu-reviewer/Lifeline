"""Exercise actual attachment bytes and empty-destination restoration."""
import pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from native_attachment_recovery import restore_preserving_source
from cross_runner_site_files import snapshot
class ExactAttachmentRecovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.site=pathlib.Path(tmp.name)/"site";self.preserved=self.site/".preserved"
        for rel in ("public/files","private/files"):(self.site/rel).mkdir(parents=True)
        (self.site/"public/files/a.txt").write_bytes(b"public fixture")
        (self.site/"private/files/b.txt").write_bytes(b"private fixture")
        self.rows=snapshot(self.site)
    def test_fresh_destination_and_preserved_source(self):
        self.assertEqual(restore_preserving_source(self.site,self.preserved,self.rows),self.rows)
        self.assertEqual(snapshot(self.site),self.rows)
        self.assertEqual(snapshot(self.preserved),self.rows)
        self.assertEqual((self.site/"private/files/b.txt").stat().st_mode&0o777,0o600)
    def test_changed_source_rejected_before_move(self):
        (self.site/"public/files/a.txt").write_bytes(b"changed")
        with self.assertRaises(ValueError):restore_preserving_source(self.site,self.preserved,self.rows)
        self.assertFalse(self.preserved.exists())
        self.assertEqual((self.site/"public/files/a.txt").read_bytes(),b"changed")
    def test_existing_preservation_destination_rejected(self):
        self.preserved.mkdir()
        with self.assertRaises(ValueError):restore_preserving_source(self.site,self.preserved,self.rows)
        self.assertEqual(snapshot(self.site),self.rows)
