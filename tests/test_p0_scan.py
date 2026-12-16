"""Coverage accounting regression tests; synthetic scanner metadata only."""
import importlib.util
from pathlib import Path
import unittest
import json
import tempfile
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("verify_p0_scan",Path(__file__).resolve().parents[1]/"ci"/"verify_p0_scan.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Coverage(unittest.TestCase):
    def baseline(self):
        inventory="libxml2-16:amd64\t2.15.2+dfsg-0.1ubuntu0.3\tlibxml2\tinstalled\nbsdutils\t1:2.41.3-3ubuntu2.4\tutil-linux\tinstalled\n"
        result={"Class":"os-pkgs","Packages":[{"Name":"libxml2-16","Version":"2.15.2+dfsg","Release":"0.1ubuntu0.3"},{"Name":"bsdutils","Version":"2.41.3","Release":"3ubuntu2.4","Epoch":1}],"Vulnerabilities":[]}
        trivy={"Metadata":{"OS":{"Family":"ubuntu","Name":"26.04"}},"Results":[result]}
        syft={"distro":{"id":"ubuntu","versionID":"26.04"},"artifacts":[{"name":"libxml2-16","version":"2.15.2+dfsg-0.1ubuntu0.3","type":"deb"},{"name":"bsdutils","version":"1:2.41.3-3ubuntu2.4","type":"deb"}]}
        grype={"matches":[],"ignoredMatches":[]}
        return inventory,trivy,syft,grype

    def test_split_debian_release_and_epoch_covered(self):
        self.assertTrue(m.evaluate(*self.baseline())["scope_pass"])
        self.assertEqual(m.trivy_debian_version({"Version":"1:2.41.3-3ubuntu2.4","Release":"3ubuntu2.4","Epoch":1}),"1:2.41.3-3ubuntu2.4")

    def test_wrong_revision_and_missing_sbom_are_not_covered(self):
        i,t,s,g=self.baseline()
        t["Results"][0]["Packages"][0]["Release"]="0.1ubuntu0.2"
        s["artifacts"].pop()
        r=m.evaluate(i,t,s,g)
        self.assertFalse(r["scope_pass"])
        self.assertEqual(len(r["missing"]["trivy"]),1)
        self.assertEqual(len(r["missing"]["syft_grype_input"]),1)

    def test_severe_finding_and_ignored_records_fail(self):
        i,t,s,g=self.baseline()
        t["Results"][0]["Vulnerabilities"]=[{"PkgName":"libxml2-16","InstalledVersion":"2.15.2+dfsg-0.1ubuntu0.3","Severity":"CRITICAL","VulnerabilityID":"TEST-CRITICAL"}]
        self.assertFalse(m.evaluate(i,t,s,g)["scope_pass"])
        t["Results"][0]["Vulnerabilities"]=[]
        g["ignoredMatches"]=[{"reason":"synthetic test only"}]
        self.assertFalse(m.evaluate(i,t,s,g)["scope_pass"])

    def test_missing_mount_keeps_scope_failed_even_with_clean_scans(self):
        i,t,s,g=self.baseline()
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            (out/"dpkg-inventory.tsv").write_text(i)
            for name,data in (("trivy-p0.json",t),("syft-p0.json",s),("grype-p0.json",g)):
                (out/name).write_text(json.dumps(data))
            (out/"native-system").mkdir()
            functions={name:"PASS" for name in ("filesystem_metadata_uuid","filesystem_consistency","pam_correct_password","pam_wrong_password_rejected","account_transition")}
            functions.update(mount_namespace="NOT_RUN_RUNNER_NAMESPACE_UNAVAILABLE",lastlog2_equivalence="PASS_PAM_SESSION_AND_LIBRARY_READ_WRITE")
            (out/"native-system"/"report.json").write_text(json.dumps(functions))
            with patch.object(m.sys,"argv",["verify_p0_scan.py",d]):
                with self.assertRaises(SystemExit) as error:
                    m.main()
            self.assertEqual(error.exception.code,1)
            report=json.loads((out/"p0-dual-scan-summary.json").read_text())
            self.assertFalse(report["scope_pass"])
            self.assertFalse(report["native_functions_pass"])
            self.assertFalse(report["release_authorized"])
