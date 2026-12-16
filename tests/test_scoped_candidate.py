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
        for name in ('before-counts','after-native-smoke-counts','after-native-tenders-counts'):
            self.put('native-evidence/'+name+'.json', {'classification':'INDEPENDENT_CONNECTION_ROLLBACK_READBACK','counts':{k:0 for k in ('Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry','Lifeline Stay','Lifeline Command','Lifeline Receipt Intent','Lifeline Shift','Lifeline Shift Payment','Lifeline Alert')}})
        def gl(kind,amount,voucher,outstanding=None):
            result={'base_debit_minor':amount,'base_credit_minor':amount,'accounts':2}
            if outstanding is not None: result['outstanding_minor']=outstanding
            return {'classification':'SCOPED_SYNTHETIC_NATIVE_READBACK','doctype':kind,'voucher':voucher,'company':'LIFELINE SYNTHETIC','release_authorized':False,'result':result}
        def alloc(count):
            return {'classification':'SCOPED_NATIVE_PAYMENT_LEDGER_READBACK','invoice':'I1','release_authorized':False,'result':{'invoice_minor':'1500','outstanding_minor':'0','active_allocation_rows':count+1,'payment_count':count}}
        results={k:'PASS' for k in ('room_replay','shift_and_receipt_intent','native_cash_replay','explicit_checkout_and_housekeeping')}
        results.update(native_invoice='I1',native_payment='P1',sequential_identical_payment_requests=100,duplicate_payments_or_receipts=0,invoice_native_readback=gl('Sales Invoice','1500','I1','0'),payment_native_readback=gl('Payment Entry','1500','P1'),payment_ledger_readback=alloc(1))
        self.put('native-evidence/native-smoke.json',{'classification':'SYNTHETIC','rollback_requested':True,'results':results})
        legs=[{'method':m,'amount_minor':'500','receipt_intent_id':'R'+str(i),'payment_id':'P'+str(i),'provider_status':s} for i,(m,s) in enumerate([('CASH','NOT_APPLICABLE'),('CASH','NOT_APPLICABLE'),('BANK_RECORDED','NOT_VERIFIED')])]
        self.put('native-evidence/native-tenders.json',{'classification':'SYNTHETIC','rollback_requested':True,'independent_invoice_gl':gl('Sales Invoice','1500','I1','0'),'independent_payment_gl':[gl('Payment Entry','500','P'+str(i)) for i in range(3)],'independent_allocations':alloc(3),'partial':{**legs[0],'invoice_id':'I1','shift_id':'S1','remaining_minor':'1000'},'split':{'invoice_id':'I1','shift_id':'S1','payments':legs[1:],'remaining_minor':'0'},'shift':{'shift_id':'S1','state':'CLOSED','expected_minor':'2000','counted_minor':'2000','difference_minor':'0','ledger_difference_minor':'0'}})
        self.put('native-evidence/durability-write.json',{'classification':'SYNTHETIC_NATIVE_DURABILITY_WRITE','release_authorized':False,'counts':{'Sales Invoice':1,'Payment Entry':1,'GL Entry':4,'Payment Ledger Entry':2,'Lifeline Stay':1,'Lifeline Command':4,'Lifeline Receipt Intent':1,'Lifeline Shift':1,'Lifeline Shift Payment':1,'Lifeline Alert':0}})
        self.put('native-evidence/database-restart.json',{'previous_pid':11,'restarted_pid':22,'shutdown':'CLEAN','database_ready':True})
        self.put('pdf-evidence/report.json', {'classification':'ACTUAL_PDF_EXTRACTION_REGRESSION_ONLY','release_authorized':False,'production_renderer':'NOT_RUN','cases':{k:{'pass':k=='equal'} for k in ('equal','amount_changed','page_missing','page_order_changed','size_changed')}})
        self.put('foundation-evidence/unit-test.log','Ran 52 tests in 0.5s\n\nOK\n')
        self.put('client-evidence/node-test.log','# tests 3\n# pass 3\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n')
    def put(self,name,data):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data if isinstance(data,str) else json.dumps(data))
    def test_complete_evidence_is_scoped_and_hashed(self):
        r=collect(self.root,self.commit,self.pipeline)
        self.assertTrue(r['scope_pass']);self.assertFalse(r['release_authorized'])
        self.assertEqual(r['commit'],self.commit);self.assertEqual(r['pipeline'],self.pipeline)
        self.assertEqual(len(r['artifacts']),15)
        self.assertEqual(r['full_browser'],'NOT_RUN')
    def test_missing_evidence_fails_closed(self):
        (self.root/'native-evidence/scope.json').unlink()
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
    def test_p0_failure_is_not_promoted(self):
        p=self.root/'foundation-evidence/p0-dual-scan-summary.json';r=json.loads(p.read_text());r['scope_pass']=False;p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
    def test_hidden_commits_and_skips_fail_closed(self):
        p=self.root/'native-evidence/after-native-smoke-counts.json';r=json.loads(p.read_text());r['counts']['Payment Entry']=1;p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
        r['counts']['Payment Entry']=0;p.write_text(json.dumps(r))
        self.put('client-evidence/node-test.log','# tests 3\n# pass 2\n# fail 0\n# cancelled 0\n# skipped 1\n# todo 0\n')
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
    def test_incorrect_native_payment_ledger_and_gl_are_rejected(self):
        p=self.root/'native-evidence/native-tenders.json';r=json.loads(p.read_text())
        r['independent_allocations']['result']['payment_count']=2;p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
        r['independent_allocations']['result']['payment_count']=3
        r['independent_payment_gl'][1]['result']['base_credit_minor']='499';p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
    def test_financial_evidence_is_bound_to_actual_vouchers_and_shift(self):
        p=self.root/'native-evidence/native-tenders.json'; original=json.loads(p.read_text())
        import copy
        for key, mutate in (
            ('wrong voucher',lambda r:r['independent_payment_gl'][1].update(voucher='OTHER')),
            ('wrong allocation invoice',lambda r:r['independent_allocations'].update(invoice='OTHER')),
            ('wrong invoice',lambda r:r['partial'].update(invoice_id='OTHER')),
            ('wrong shift',lambda r:r['shift'].update(shift_id='OTHER')),
            ('wrong company',lambda r:r['independent_invoice_gl'].update(company='OTHER')),
            ('empty receipt',lambda r:r['split']['payments'][0].update(receipt_intent_id='')),
        ):
            with self.subTest(key=key):
                r=copy.deepcopy(original);mutate(r);p.write_text(json.dumps(r))
                with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
    def test_full_payment_evidence_is_bound_to_original_vouchers(self):
        p=self.root/'native-evidence/native-smoke.json';r=json.loads(p.read_text())
        r['results']['payment_native_readback']['voucher']='OTHER';p.write_text(json.dumps(r))
        with self.assertRaises(ValueError):collect(self.root,self.commit,self.pipeline)
if __name__=='__main__':unittest.main()
