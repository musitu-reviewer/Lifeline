import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ci'))
from collect_scoped_candidate import collect

class CandidateEvidence(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.commit = 'a' * 40
        self.pipeline = '123'
        self.put('foundation-evidence/source-integrity.json', {'classification':'RECOVERED_SOURCE_INTEGRITY_AND_STATIC_PARSE_ONLY','source_files_verified':68,'release_authorized':False})
        self.put('foundation-evidence/p0-dual-scan-summary.json', {'classification':'SCOPED_UBUNTU_INSTALLED_PACKAGE_METADATA_DUAL_SCAN','scope_pass':True,'native_functions_pass':True,'ignored_records':0,'missing':{'trivy':[],'syft_grype_input':[]},'p0_severe_findings':{'trivy':[],'grype':[]},'release_authorized':False})
        self.put('foundation-evidence/native-image-lock.json', {'classification':'PUBLISHER_IMAGE_MANIFEST_LOCK_ONLY','images':{k:{'platform':'linux/amd64','manifest_digest':'sha256:'+'b'*64} for k in ('erpnext','mariadb','redis')},'release_authorized':False})
        self.put('native-evidence/scope.json', {'classification':'SCOPED_NATIVE_SYNTHETIC_BASELINE','release_authorized':False,'independent_scanners':'NOT_RUN','full_browser':'NOT_RUN'})
        self.put('native-evidence/durability-replay.json', {'classification':'SYNTHETIC_NATIVE_RESTART_REPLAY','identical_replays':100,'duplicate_records':0,'release_authorized':False})
        for name in ('before-counts','after-smoke-counts','after-tenders-counts'):
            self.put('native-evidence/'+name+'.json', {'classification':'INDEPENDENT_CONNECTION_ROLLBACK_READBACK','counts':{k:0 for k in ('Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry','Lifeline Stay','Lifeline Command','Lifeline Receipt Intent','Lifeline Shift','Lifeline Shift Payment','Lifeline Alert')}})
        self.put('pdf-evidence/report.json', {'classification':'ACTUAL_PDF_EXTRACTION_REGRESSION_ONLY','release_authorized':False,'production_renderer':'NOT_RUN','cases':{k:{'pass':k=='equal'} for k in ('equal','amount_changed','page_missing','page_order_changed','size_changed')}})
        self.put('foundation-evidence/unit-test.log','Ran 52 tests in 0.5s\n\nOK\n')
        self.put('client-evidence/node-test.log','# tests 3\n# pass 3\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n')
    def put(self,name,data):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data if isinstance(data,str) else json.dumps(data))
    def test_complete_evidence_is_scoped_and_hashed(self):
        r=collect(self.root,self.commit,self.pipeline)
        self.assertTrue(r['scope_pass']);self.assertFalse(r['release_authorized'])
        self.assertEqual(r['commit'],self.commit);self.assertEqual(r['pipeline'],self.pipeline)
        self.assertEqual(len(r['artifacts']),11)
        self.assertEqual(r['full_browser'],'NOT_RUN')
    def test_missing_evidence_fails_closed(self):
        (self.root/'native-evidence/scope.json').unlink()
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
    def test_p0_failure_is_not_promoted(self):
        p=self.root/'foundation-evidence/p0-dual-scan-summary.json';r=json.loads(p.read_text());r['scope_pass']=False;p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
    def test_hidden_commits_and_skips_fail_closed(self):
        p=self.root/'native-evidence/after-smoke-counts.json';r=json.loads(p.read_text());r['counts']['Payment Entry']=1;p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
        r['counts']['Payment Entry']=0;p.write_text(json.dumps(r))
        self.put('client-evidence/node-test.log','# tests 3\n# pass 2\n# fail 0\n# cancelled 0\n# skipped 1\n# todo 0\n')
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
if __name__=='__main__':unittest.main()
