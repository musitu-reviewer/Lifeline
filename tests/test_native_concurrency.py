import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ci'))
from native_concurrency import validate_wave, verify_delta, verify_connections, error_location, validate_distinct_wave

class ConcurrencyOracle(unittest.TestCase):
    def setUp(self):
        self.result={'payment_id':'P1','receipt_intent_id':'R1','invoice_id':'I1','remaining_minor':'0'}
        self.ok={'worker':0,'results':[self.result],'errors':[]}
        self.lost={'worker':1,'results':[],'errors':['QueryDeadlockError']}
    def test_first_wave_requires_at_least_one_acknowledged_identical_result(self):
        self.assertEqual(validate_wave([self.ok,self.lost],2,1,True),self.result)
        with self.assertRaises(ValueError):validate_wave([dict(self.lost,worker=0),self.lost],2,1,True)
    def test_incomplete_duplicate_or_conflicting_worker_reports_fail(self):
        for reports in ([self.ok],[self.ok,self.ok],[self.ok,dict(self.ok,worker=1,results=[dict(self.result,payment_id='P2')])]):
            with self.subTest(reports=reports):
                with self.assertRaises(ValueError):validate_wave(reports,2,1,True)
    def test_replay_requires_every_attempt_to_succeed(self):
        with self.assertRaises(ValueError):validate_wave([self.ok,self.lost],2,1,False,self.result)
        self.assertEqual(validate_wave([self.ok,dict(self.ok,worker=1)],2,1,False,self.result),self.result)
        with self.assertRaises(ValueError):validate_wave([self.ok,dict(self.ok,worker=1)],2,2,False,self.result)
    def test_exact_count_delta_rejects_extra_or_missing_records(self):
        before={'Sales Invoice':1,'Payment Entry':1,'GL Entry':4,'Payment Ledger Entry':2,'Lifeline Stay':1,'Lifeline Command':4,'Lifeline Receipt Intent':1,'Lifeline Shift':1,'Lifeline Shift Payment':1,'Lifeline Alert':0}
        after=dict(before,**{'Payment Entry':2,'GL Entry':6,'Payment Ledger Entry':3,'Lifeline Command':5,'Lifeline Receipt Intent':2,'Lifeline Shift Payment':2})
        self.assertEqual(verify_delta(before,after),{'Payment Entry':1,'GL Entry':2,'Payment Ledger Entry':1,'Lifeline Command':1,'Lifeline Receipt Intent':1,'Lifeline Shift Payment':1})
        with self.assertRaises(ValueError):verify_delta(before,dict(after,**{'Payment Entry':3}))
        with self.assertRaises(ValueError):verify_delta(before,dict(after,**{'Lifeline Receipt Intent':1}))
    def test_distinct_ready_native_connections(self):
        reports=[{'connection_id':i+1} for i in range(100)]
        self.assertEqual(verify_connections(reports,100),100)
        with self.assertRaises(ValueError):verify_connections(reports[:-1],100)
        with self.assertRaises(ValueError):verify_connections(reports[:-1]+[reports[0]],100)
        with self.assertRaises(ValueError):verify_connections([{'connection_id':True}]+reports[1:],100)
    def test_first_wave_rejects_unclassified_errors(self):
        with self.assertRaises(ValueError):
            validate_wave([self.ok,dict(self.lost,errors=['ConnectionError'])],2,1,True)
        with self.assertRaises(ValueError):
            validate_wave([self.ok,dict(self.lost,setup_failed='QueryDeadlockError')],2,1,True)
    def test_diagnostic_does_not_include_exception_message_or_locals(self):
        try:
            raise ValueError('private fixture value')
        except ValueError as exc:
            diagnostic=error_location(exc)
        self.assertNotIn('private fixture value',str(diagnostic))
        self.assertTrue(all(set(f)=={'file','function','line'} for f in diagnostic))
    def test_distinct_command_wave_requires_ten_independent_outcomes(self):
        reports=[]
        for i in range(100):
            g=i%10
            result={'payment_id':f'P{g}','receipt_intent_id':f'R{g}','invoice_id':'I1','shift_id':'S1','amount_minor':'150','currency':'USD','remaining_minor':str(150*g)}
            reports.append({'worker':i,'results':[result],'errors':[]})
        expected=validate_distinct_wave(reports,100,10)
        self.assertEqual(len(expected),10)
        self.assertEqual(validate_distinct_wave(reports,100,10,expected),expected)
        with self.assertRaises(ValueError):validate_distinct_wave(reports[:-1],100,10)
        changed=[dict(r) for r in reports]
        changed[10]['results']=[dict(changed[10]['results'][0],payment_id='WRONG')]
        with self.assertRaises(ValueError):validate_distinct_wave(changed,100,10)
        changed=[dict(r,results=[dict(r['results'][0],remaining_minor='0')]) for r in reports]
        with self.assertRaises(ValueError):validate_distinct_wave(changed,100,10)
