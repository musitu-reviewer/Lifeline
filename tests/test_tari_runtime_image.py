import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from verify_tari_runtime_image import coverage
class TariRuntimeCoverage(unittest.TestCase):
    def setUp(self):
        self.inventory="libc6\t2.43-2ubuntu2.7\tinstalled\n"
        self.t={"Metadata":{"OS":{"Family":"ubuntu","Name":"26.04"}},"Results":[{"Class":"os-pkgs","Packages":[{"Name":"libc6","Version":"2.43","Release":"2ubuntu2.7"}]}]}
        self.s={"distro":{"id":"ubuntu","versionID":"26.04"},"artifacts":[{"name":"libc6","version":"2.43-2ubuntu2.7","type":"deb"}]}
        self.g={"matches":[]}
    def check(self):return coverage(self.inventory,self.t,self.s,self.g,0)["model_image_security_gate"]
    def test_complete_scans_pass(self):self.assertTrue(self.check())
    def test_non_os_high_is_not_ignored(self):
        self.t["Results"].append({"Class":"lang-pkgs","Vulnerabilities":[{"Severity":"HIGH"}]})
        self.assertFalse(self.check())
    def test_grype_suppressed_record_blocks(self):
        self.g["ignoredMatches"]=[{}]
        self.assertFalse(self.check())
    def test_missing_package_blocks(self):
        self.s["artifacts"]=[{"name":"other","version":"1","type":"deb"}]
        self.assertFalse(self.check())
