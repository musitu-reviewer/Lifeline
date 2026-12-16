"""Verify byte-exact native application package admission."""
import pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from verify_native_imports import verify_package_files
class NativePackageIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.source=pathlib.Path(tmp.name)/"source";self.installed=pathlib.Path(tmp.name)/"installed"
        for root in (self.source,self.installed):
            (root/"page").mkdir(parents=True)
            (root/"api.py").write_bytes(b"pass\n")
            (root/"page/reception.js").write_bytes(b"// native page\n")
            (root/"page/reception.json").write_bytes(b"{}\n")
    def test_exact_files_and_generated_bytecode(self):
        (self.installed/"__pycache__").mkdir()
        (self.installed/"__pycache__/api.cpython-314.pyc").write_bytes(b"generated")
        self.assertEqual(set(verify_package_files(self.source,self.installed)),{"api.py","page/reception.js","page/reception.json"})
    def test_changed_page_rejected(self):
        (self.installed/"page/reception.js").write_bytes(b"different")
        with self.assertRaises(ValueError):verify_package_files(self.source,self.installed)
    def test_missing_schema_rejected(self):
        (self.installed/"page/reception.json").unlink()
        with self.assertRaises(ValueError):verify_package_files(self.source,self.installed)
    def test_extra_module_rejected(self):
        (self.installed/"extra.py").write_bytes(b"pass")
        with self.assertRaises(ValueError):verify_package_files(self.source,self.installed)
    def test_symbolic_link_rejected(self):
        (self.installed/"page/reception.js").unlink()
        (self.installed/"page/reception.js").symlink_to(self.source/"page/reception.js")
        with self.assertRaises(ValueError):verify_package_files(self.source,self.installed)
