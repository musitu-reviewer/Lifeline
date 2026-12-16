"""Coverage accounting regression tests; synthetic scanner metadata only."""
import importlib.util
from pathlib import Path
import unittest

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
