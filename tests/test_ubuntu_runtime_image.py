"""Synthetic scanner contract tests, no real target or vulnerability execution."""
import contextlib,importlib,io,json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
m=importlib.import_module("verify_ubuntu_runtime_image")
class RuntimeImageGate(unittest.TestCase):
    def fixture(self,d):
        py={"lifeline-hospitality":"0.1.0",**{f"fixture-{i}":"1.0" for i in range(225)}}
        t={"Metadata":{"OS":{"Family":"ubuntu","Name":"26.04"}},"Results":[{"Class":"os-pkgs","Packages":[{"Name":"bsdutils","Version":"2.41.3","Release":"3ubuntu2.4","Epoch":1}],"Vulnerabilities":[]},{"Type":"python-pkg","Packages":[{"Name":n,"Version":v} for n,v in py.items()],"Vulnerabilities":[]}]}
        s={"distro":{"id":"ubuntu","versionID":"26.04"},"artifacts":[{"name":"bsdutils","version":"1:2.41.3-3ubuntu2.4","type":"deb"},*({"name":n,"version":v,"type":"python"} for n,v in py.items())]}
        g={"matches":[],"ignoredMatches":[]}
        (d/"dpkg.tsv").write_text("bsdutils:amd64\t1:2.41.3-3ubuntu2.4\tinstalled\n")
        (d/"runtime-exit.txt").write_text("0\n")
        (d/"image-id.txt").write_text("sha256:"+"a"*64+"\n")
        return {"trivy.json":t,"syft.json":s,"grype.json":g,"python-inventory.json":py,"secret-count.json":{"detected":0}}
    def evaluate(self,edit=lambda r:None):
        with tempfile.TemporaryDirectory() as temp:
            d=pathlib.Path(temp);r=self.fixture(d);edit(r)
            for k,v in r.items():(d/k).write_text(json.dumps(v))
            with contextlib.redirect_stdout(io.StringIO()):rc=m.main(d)
            return rc,json.loads((d/"summary.json").read_text())
    def test_exact_coverage_and_debian_epoch(self):
        rc,r=self.evaluate()
        self.assertEqual(rc,0);self.assertTrue(r["image_security_gate"])
        self.assertFalse(r["release_authorized"])
        self.assertEqual(r["native_site"],"NOT_RUN")
    def test_missing_python_inventory_blocks(self):
        rc,r=self.evaluate(lambda x:x["syft.json"]["artifacts"].pop())
        self.assertEqual(rc,1);self.assertTrue(r["missing_coverage"]["syft_python"])
    def test_wrong_os_revision_blocks(self):
        def edit(x):x["trivy.json"]["Results"][0]["Packages"][0]["Release"]="3ubuntu2.3"
        rc,r=self.evaluate(edit)
        self.assertEqual(rc,1);self.assertTrue(r["missing_coverage"]["trivy_os"])
    def test_critical_high_and_ignored_findings_block(self):
        def critical(x):x["trivy.json"]["Results"][0]["Vulnerabilities"]=[{"Severity":"CRITICAL"}]
        def high(x):x["grype.json"]["matches"]=[{"vulnerability":{"severity":"High"},"artifact":{"name":"fixture","version":"1.0","type":"python"}} for _ in range(48)]
        def ignored(x):x["grype.json"]["ignoredMatches"]=[{}]
        for edit in (critical,high,ignored):
            with self.subTest(edit=edit.__name__):self.assertEqual(self.evaluate(edit)[0],1)
    def test_nonzero_secret_blocks(self):
        self.assertEqual(self.evaluate(lambda x:x["secret-count.json"].update(detected=1))[0],1)
