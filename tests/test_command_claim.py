import json
import unittest
from lifeline_hospitality.command_claim import execute
from lifeline_hospitality import policy

class CommandDB:
    """Boundary double; not native SQL or transaction qualification."""
    def __init__(self):
        self.row=None
        self.calls=[]
    def sql(self,query,args,as_dict=False):
        self.calls.append(query.split()[0])
        if query.startswith("INSERT"):
            if self.row is None:
                self.row=dict(command_id=args[1],operation=args[2],payload_sha256=args[3],actor=args[4],result_json=args[5])
        elif query.startswith("SELECT"):
            return [dict(self.row)] if self.row else []
        elif query.startswith("UPDATE"):
            if self.row["result_json"]==args[5]:
                self.row["result_json"]=args[0]
        else:
            raise AssertionError(query)

class CommandClaim(unittest.TestCase):
    def test_claim_precedes_action_and_replay_is_readback(self):
        db=CommandDB(); effects=[]
        def action():
            self.assertIn("_pending_claim",json.loads(db.row["result_json"]))
            effects.append(1)
            return {"payment_id":"SYNTHETIC-1"}
        self.assertEqual(execute(db,"key","PAY","hash","actor",action),{"payment_id":"SYNTHETIC-1"})
        self.assertEqual(execute(db,"key","PAY","hash","actor",action),{"payment_id":"SYNTHETIC-1"})
        self.assertEqual(effects,[1])
        self.assertEqual(db.calls,["INSERT","SELECT","UPDATE","SELECT","INSERT","SELECT"])

    def test_conflicting_actor_or_payload_never_executes(self):
        db=CommandDB()
        execute(db,"key","PAY","hash","actor",lambda:{"ok":True})
        for phash,actor in [("changed","actor"),("hash","other")]:
            with self.assertRaises(policy.Conflict):
                execute(db,"key","PAY",phash,actor,lambda:self.fail("Unexpected action"))

    def test_unresolved_claim_fails_closed(self):
        db=CommandDB()
        def fail():
            raise RuntimeError("Synthetic precommit failure")
        with self.assertRaises(RuntimeError):
            execute(db,"key","PAY","hash","actor",fail)
        # Simulates a wrongly persisted pending claim, not normal rollback.
        with self.assertRaises(policy.Conflict):
            execute(db,"key","PAY","hash","actor",lambda:self.fail("Unexpected retry"))


    def test_admitted_finance_replay_never_writes(self):
        db=CommandDB()
        held=[]
        effects=[]
        def admitted(): held.append(True)
        def action():
            effects.append(1)
            return {"payment_id":"SYNTHETIC-2"}
        result=execute(db,"key","PAY","hash","actor",action,assert_admitted=admitted)
        self.assertEqual(db.calls,["SELECT","INSERT","SELECT","UPDATE","SELECT"])
        self.assertEqual(effects,[1])
        db.calls.clear()
        self.assertEqual(execute(db,"key","PAY","hash","actor",lambda:self.fail("Replay mutated"),assert_admitted=admitted),result)
        self.assertEqual(db.calls,["SELECT"])
        self.assertGreaterEqual(len(held),5)

    def test_admission_lost_before_action_fails_closed(self):
        db=CommandDB()
        calls=[]
        def admitted():
            calls.append(1)
            if len(calls)==2: raise policy.Conflict("Admission lost")
        with self.assertRaises(policy.Conflict):
            execute(db,"key","PAY","hash","actor",lambda:self.fail("Action without admission"),assert_admitted=admitted)
        self.assertEqual(db.calls,["SELECT"])
        self.assertIsNone(db.row)
