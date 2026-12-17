"""Strict zero-severity contract: synthetic scanner reports, never real release approval."""
import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci"))
import verify_ubuntu_runtime_image as runtime
import verify_combined_evidence as combined

class ZeroSeverityContract(unittest.TestCase):
    def scan(self,scanner=None,severity="HIGH",ignored=False):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            names={"lifeline-hospitality":"0.1.0",**{f"synthetic-{i}":"1.0" for i in range(225)}}
            (root/"dpkg.tsv").write_text("example\t1.0\tinstalled\n")
            (root/"python-inventory.json").write_text(json.dumps(names))
            t={"Metadata":{"OS":{"Family":"ubuntu","Name":"26.04"}},"Results":[{"Class":"os-pkgs","Packages":[{"Name":"example","Version":"1.0"}]},{"Type":"python-pkg","Packages":[{"Name":k,"Version":v} for k,v in names.items()],"Vulnerabilities":[{"Severity":severity}] if scanner=="trivy" else []}]}
            s={"distro":{"id":"ubuntu","versionID":"26.04"},"artifacts":[{"type":"deb","name":"example","version":"1.0"}]+[{"type":"python","name":k,"version":v} for k,v in names.items()]}
            g={"matches":[{"vulnerability":{"severity":severity},"artifact":{"name":"fixture","version":"1.0","type":"python"}}] if scanner=="grype" else [],"ignoredMatches":[{}] if ignored else []}
            for name,data in (("trivy.json",t),("syft.json",s),("grype.json",g),("secret-count.json",{"detected":0})):
                (root/name).write_text(json.dumps(data))
            (root/"runtime-exit.txt").write_text("0")
            (root/"image-id.txt").write_text("sha256:"+"a"*64+"\n")
            with contextlib.redirect_stdout(io.StringIO()):rc=runtime.main(root)
            return rc,json.loads((root/"summary.json").read_text())
    def test_zero_is_accepted_at_scoped_security_gate(self):
        rc,r=self.scan()
        self.assertEqual(rc,0);self.assertTrue(r["image_security_gate"])
        self.assertFalse(r["release_authorized"])
    def test_one_high_from_either_scanner_fails(self):
        for scanner in ("trivy","grype"):
            with self.subTest(scanner=scanner):
                rc,r=self.scan(scanner)
                self.assertEqual(rc,1);self.assertFalse(r["image_security_gate"])
    def test_critical_or_ignored_remains_failed(self):
        self.assertEqual(self.scan("grype","CRITICAL")[0],1)
        self.assertEqual(self.scan(ignored=True)[0],1)
    def test_independent_review_rejects_one_high_before_other_evidence(self):
        from phase1_risk import evaluate
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); d=root/"runtime-image"; d.mkdir()
            image="sha256:"+"a"*64
            t={"Metadata":{"OS":{"Family":"ubuntu","Name":"26.04"}},"Results":[{"Vulnerabilities":[{"Severity":"HIGH","PkgName":"example","InstalledVersion":"1.0","VulnerabilityID":"CVE-TEST"}]}]}
            s={"distro":{"id":"ubuntu","versionID":"26.04"},"artifacts":[{"name":"example","type":"deb","version":"1.0"}]}
            g={"matches":[]}
            inventory="example\t1.0\tinstalled\n"
            for name,data in (("trivy.json",t),("syft.json",s),("grype.json",g)):
                (d/name).write_text(json.dumps(data))
            (d/"dpkg.tsv").write_text(inventory)
            risk=evaluate(t,s,g,inventory,None,image)
            self.assertFalse(risk["accepted"])
            report={"image_security_gate":False,"phase1_security_gate":True,"phase1_residual_risk":risk,"secret_count":0,"ignored_records":0,"missing_coverage":{},"runtime_exit":0,
                    "severe_counts":{"trivy":{"critical":0,"high":1},"grype":{"critical":0,"high":0}}}
            def read(*args):
                if args[1]=="runtime-image/summary.json":return report
                self.fail("Independent review advanced beyond failing security gate")
            with patch.object(combined,"inventory",return_value={}),patch.object(combined,"bind_image",return_value=image),patch.object(combined,"read",side_effect=read):
                with self.assertRaisesRegex(ValueError,"Independent residual risk evaluation failed"):combined.review(root)
if __name__=="__main__":unittest.main(verbosity=2)
