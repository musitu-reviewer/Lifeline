"""Local boundary test for synthetic native conflict-recovery harness."""
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('native_concurrent_payment',Path(__file__).resolve().parents[1]/'ci/native_concurrent_payment.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class Conflict(Exception): pass

class Database:
    def __init__(self): self.events=[]
    def commit(self): self.events.append('commit')
    def rollback(self): self.events.append('rollback')

class NativeRetry(unittest.TestCase):
    def test_known_conflict_restarts_same_operation_before_commit(self):
        db=Database();key='same-request';calls=[]
        def operation():
            calls.append(key)
            if len(calls)==1: raise Conflict('native transaction conflict')
            return {'payment_id':'native-1'}
        result,attempts=module.run_payment_transaction(db,operation,Conflict,lambda _:None)
        self.assertEqual(result,{'payment_id':'native-1'})
        self.assertEqual(attempts,2)
        self.assertEqual(calls,[key,key])
        self.assertEqual(db.events,['rollback','commit'])

    def test_persistent_conflict_fails_closed(self):
        db=Database();calls=[]
        def operation(): calls.append(1);raise Conflict('persistent')
        with self.assertRaises(Conflict): module.run_payment_transaction(db,operation,Conflict,lambda _:None)
        self.assertEqual(len(calls),5)
        self.assertEqual(db.events,['rollback']*5)

    def test_unknown_operation_or_commit_error_never_retried(self):
        db=Database();calls=[]
        def operation(): calls.append(1);raise ValueError('not a retryable conflict')
        with self.assertRaises(ValueError):module.run_payment_transaction(db,operation,Conflict,lambda _:None)
        self.assertEqual(calls,[1]);self.assertEqual(db.events,[])
        def successful():calls.append(2);return {'payment_id':'native-1'}
        def commit():raise Conflict('ambiguous commit outcome')
        db.commit=commit
        with self.assertRaises(Conflict):module.run_payment_transaction(db,successful,Conflict,lambda _:None)
        self.assertEqual(calls,[1,2])
