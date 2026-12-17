"""Replay real prior raw scanner data; integrity proof is a synthetic test fixture only."""
import copy,json,os,pathlib,unittest,zipfile
from phase1_risk import evaluate,HASHES,VERSION
IMAGE='sha256:'+'a'*64
class RiskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(os.environ['LIFELINE_RAW_SCAN_FIXTURE']) as z:
            cls.raw=tuple(json.loads(z.read('runtime-image/'+n+'.json')) for n in ('trivy','syft','grype'))
            cls.inventory=z.read('runtime-image/dpkg.tsv').decode()
    def fixture(self):
        t,s,g=copy.deepcopy(self.raw)
        p={'classification':'SCOPED_EXACT_IMAGE_SHADOW_PACKAGE_INTEGRITY_NOT_RELEASE','image_id':IMAGE,
           'publisher_notice':'USN-9867-1','version':VERSION,'signed_package_sha256':HASHES.copy(),
           'installed_control_metadata_match':True,'dpkg_verify_exit':0,'dpkg_verify_output':'','release_authorized':False}
        return t,s,g,self.inventory,p
    def test_only_named_residuals(self):
        t,s,g,i,p=self.fixture()
        r=evaluate(t,s,g,i,p,IMAGE)
        self.assertTrue(r['accepted']);self.assertFalse(r['release_authorized'])
        self.assertEqual([len(v) for v in r['records'].values()],[2,2])
    def test_missing_wrong_or_failed_proof(self):
        for key,value in [('image_id','sha256:'+'b'*64),('dpkg_verify_exit',1),('installed_control_metadata_match',False),('signed_package_sha256',{}),('version','other'),('release_authorized',True)]:
            with self.subTest(key=key):
                t,s,g,i,p=self.fixture();p[key]=value
                self.assertFalse(evaluate(t,s,g,i,p,IMAGE)['accepted'])
        t,s,g,i,p=self.fixture();self.assertFalse(evaluate(t,s,g,i,None,IMAGE)['accepted'])
    def test_unrelated_duplicate_or_critical(self):
        for case in ('other','duplicate','critical','version','source','scanner_disagreement','ignored'):
            with self.subTest(case=case):
                t,s,g,i,p=self.fixture()
                rows=next(r['Vulnerabilities'] for r in t['Results'] if any(v['Severity']=='HIGH' for v in r.get('Vulnerabilities') or []))
                row=next(v for v in rows if v['Severity']=='HIGH')
                if case=='other':row['VulnerabilityID']='CVE-2026-99999'
                elif case=='critical':row['Severity']='CRITICAL'
                elif case=='version':row['InstalledVersion']='1:4.17.4-2ubuntu3.1'
                elif case=='source':row['DataSource']['ID']='other'
                elif case=='scanner_disagreement':rows.remove(row)
                elif case=='ignored':g['ignoredMatches']=[{}]
                else:rows.append(copy.deepcopy(row))
                self.assertFalse(evaluate(t,s,g,i,p,IMAGE)['accepted'])
    def test_zero_still_passes_without_proof(self):
        t,s,g,i,p=self.fixture()
        for r in t['Results']:r['Vulnerabilities']=[v for v in r.get('Vulnerabilities') or [] if v['Severity'] not in ('CRITICAL','HIGH')]
        g['matches']=[m for m in g['matches'] if m['vulnerability']['severity'].upper() not in ('CRITICAL','HIGH')]
        self.assertTrue(evaluate(t,s,g,i,None,IMAGE)['accepted'])
    def test_native_version_mismatch(self):
        t,s,g,i,p=self.fixture()
        self.assertFalse(evaluate(t,s,g,i.replace('passwd\t'+VERSION,'passwd\t1:4.17.4-2ubuntu3.1'),p,IMAGE)['accepted'])
