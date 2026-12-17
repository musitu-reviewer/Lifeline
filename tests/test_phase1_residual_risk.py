import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ci'))
from verify_phase1_residual_risk import assess

V = '1:4.17.4-2ubuntu3.2'
C = 'CVE-2026-150246'
P = ('passwd', 'login.defs')

def fixture():
    t = {'Metadata': {'OS': {'Family': 'ubuntu', 'Name': '26.04'}}, 'Results': [{'Class': 'os-pkgs', 'Type': 'ubuntu', 'Packages': [{'Name': p, 'Version': V, 'SrcName': 'shadow'} for p in P], 'Vulnerabilities': [{'PkgName': p, 'InstalledVersion': V, 'VulnerabilityID': C, 'Severity': 'HIGH'} for p in P]}]}
    s = {'distro': {'id': 'ubuntu', 'versionID': '26.04'}, 'artifacts': [{'name': p, 'version': V, 'type': 'deb'} for p in P]}
    g = {'matches': [{'artifact': {'name': p, 'version': V, 'type': 'deb'}, 'vulnerability': {'id': C, 'severity': 'High', 'namespace': 'ubuntu:distro:ubuntu:26.04'}} for p in P], 'ignoredMatches': []}
    inventory = '\n'.join(f'{p}\t{V}\tinstalled' for p in P)
    return t, s, g, inventory

class ResidualRiskTests(unittest.TestCase):
    def test_two_exact_findings_are_review_candidates_not_release(self):
        r = assess(*fixture())
        self.assertTrue(r['identity_match'])
        self.assertFalse(r['release_authorized'])
        self.assertFalse(r['automated_gate_changed'])
        self.assertEqual(r['raw_counts'], {'trivy': {'critical': 0, 'high': 2}, 'grype': {'critical': 0, 'high': 2}})
    def test_unrelated_same_count_is_rejected(self):
        t,s,g,d = fixture(); t['Results'][0]['Vulnerabilities'][0]['VulnerabilityID'] = 'CVE-2026-999999'
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_duplicate_is_rejected(self):
        t,s,g,d = fixture(); g['matches'][1] = copy.deepcopy(g['matches'][0])
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_wrong_version_is_rejected(self):
        t,s,g,d = fixture(); g['matches'][0]['artifact']['version'] = '1:4.17.4-2ubuntu3.1'
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_wrong_ecosystem_is_rejected(self):
        t,s,g,d = fixture(); g['matches'][0]['artifact']['type'] = 'python'
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_critical_is_rejected(self):
        t,s,g,d = fixture(); g['matches'][0]['vulnerability']['severity'] = 'Critical'
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_suppression_is_rejected(self):
        t,s,g,d = fixture(); g['ignoredMatches'] = [{}]
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_missing_catalog_is_rejected(self):
        t,s,g,d = fixture(); s['artifacts'].pop()
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_missing_installed_package_is_rejected(self):
        t,s,g,d = fixture(); d = d.splitlines()[0]
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_wrong_distro_is_rejected(self):
        t,s,g,d = fixture(); s['distro']['versionID'] = '24.04'
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_extra_unrelated_high_is_rejected(self):
        t,s,g,d = fixture(); g['matches'].append({'artifact': {'name': 'other', 'version': '1', 'type': 'deb'}, 'vulnerability': {'id': C, 'severity': 'High'}})
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_malformed_finding_fails_closed(self):
        t,s,g,d = fixture(); g['matches'][0] = {'vulnerability': {'severity': 'High'}}
        self.assertFalse(assess(t,s,g,d)['identity_match'])
    def test_no_remaining_findings_is_not_an_exception(self):
        t,s,g,d = fixture(); g['matches']=[];t['Results'][0]['Vulnerabilities']=[]
        self.assertTrue(assess(t,s,g,d)['identity_match'])
        self.assertFalse(assess(t,s,g,d)['exception_needed'])

if __name__ == '__main__': unittest.main()
