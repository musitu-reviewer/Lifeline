import unittest
from lifeline_hospitality.finance_guard import acquire, require_held, LOCK_NAME, WAIT_SECONDS
from lifeline_hospitality import policy

class Hooks:
    def __init__(self): self.callbacks=[]
    def add(self,callback): self.callbacks.append(callback)
    def run(self):
        callbacks,self.callbacks=self.callbacks,[]
        for callback in callbacks: callback()

class DB:
    def __init__(self,holder=None,admitted=True):
        self.holder=holder; self.admitted=admitted
        self.after_commit=Hooks();self.after_rollback=Hooks();self.calls=[]
    def sql(self,q,args):
        self.calls.append((q,args))
        if q.startswith("SELECT IS_USED_LOCK"):return [(self.holder,42)]
        if q.startswith("SELECT GET_LOCK"):
            if not self.admitted:return [(0,)]
            self.holder=42;return [(1,)]
        if q.startswith("SELECT RELEASE_LOCK"):
            self.holder=None;return [(1,)]
        raise AssertionError(q)

class FinanceGuard(unittest.TestCase):
    def test_reentrant_commit_release(self):
        db=DB()
        acquire(db,"lifeline-v4.test");acquire(db,"lifeline-v4.test")
        self.assertEqual(len([q for q,args in db.calls if "GET_LOCK" in q]),1)
        self.assertEqual(db.holder,42)
        db.after_commit.run();self.assertIsNone(db.holder)
        self.assertEqual(db.calls[-1][1],(LOCK_NAME,))
    def test_rollback_and_timeout(self):
        db=DB();acquire(db,"lifeline-v4.test");db.after_rollback.run()
        self.assertIsNone(db.holder)
        db=DB(holder=77,admitted=False)
        with self.assertRaises(policy.Conflict):acquire(db,"lifeline-v4.test")
        self.assertEqual(db.calls[-1][1],(LOCK_NAME,WAIT_SECONDS))
        self.assertEqual(db.after_commit.callbacks,[])
    def test_scope_and_hooks_fail_closed(self):
        db=DB()
        with self.assertRaises(policy.Conflict):acquire(db,"other.test")
        db.after_commit=None
        with self.assertRaises(policy.Conflict):acquire(db,"lifeline-v4.test")
        self.assertEqual(db.calls,[])


    def test_missing_or_foreign_lock_denied(self):
        for holder in (None,77):
            with self.assertRaises(policy.Conflict): require_held(DB(holder=holder))
        self.assertEqual(require_held(DB(holder=42)),42)
