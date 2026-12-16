import unittest
from lifeline_hospitality import policy as p
class Receipt(unittest.TestCase):
 def test_attempt_fencing(self):
    x=p.receipt_event({"state":"PENDING","attempt_id":None},"DISPATCH","a")
    self.assertEqual(x,{"state":"DISPATCHING","attempt_id":"a"})
    with self.assertRaises(p.Conflict): p.receipt_event(x,"DRIVER_ACK","b")
    y=p.receipt_event(x,"INTERRUPTED","a")
    self.assertEqual(y["state"],"UNKNOWN")
    with self.assertRaises(p.Conflict): p.receipt_event(y,"DISPATCH","b")
    self.assertEqual(p.receipt_event(y,"OPERATOR_CONFIRMS","a")["state"],"PHYSICAL_CONFIRMED")
 def test_no_attempt_reuse(self):
    x=p.receipt_event({"state":"PENDING","attempt_id":None},"DISPATCH","a")
    y=p.receipt_event(x,"PROVEN_NOT_SUBMITTED","a")
    with self.assertRaises(p.Conflict): p.receipt_event(y,"DISPATCH","a")
    self.assertEqual(p.receipt_event(y,"DISPATCH","b")["attempt_id"],"b")
 def test_copy_gate(self):
    for s in ["PENDING","DISPATCHING","DRIVER_ACCEPTED"]:
      with self.assertRaises(p.Conflict): p.copy_reason(s,"paper lost")
    self.assertEqual(p.copy_reason("UNKNOWN"," paper lost "),"paper lost")
    with self.assertRaises(p.Invalid): p.copy_reason("PHYSICAL_CONFIRMED"," ")
class Shift(unittest.TestCase):
 def test_exact_count(self):
    self.assertEqual(p.reconcile_shift("1000","2500",[1500],1500),{"expected_minor":"2500","counted_minor":"2500","difference_minor":"0","state":"CLOSED","ledger_difference_minor":"0"})
 def test_discrepancy_and_unmapped_gl(self):
    self.assertEqual(p.reconcile_shift("1000","2400",[1500],1500)["state"],"REVIEW_REQUIRED")
    self.assertEqual(p.reconcile_shift("1000","2500",[1500],1600)["ledger_difference_minor"],"100")
    self.assertEqual(p.reconcile_shift("1000","2500",[1500],1600)["state"],"REVIEW_REQUIRED")
 def test_invalid_count(self):
    for val in [True,1.1,-1]:
      with self.assertRaises(p.Invalid): p.reconcile_shift("0","0",[val],0)
class Tari(unittest.TestCase):
 def test_allowlist(self):
    self.assertEqual(p.read_intent('{"tool":"rooms.list_available","args":{}}'),"rooms.list_available")
    self.assertEqual(p.read_intent('{"tool":"stays.list_due","args":{}}'),"stays.list_due")
    for v in ['{"tool":"checkout","args":{}}','{"tool":"rooms.list_available","args":{"tenant":"other"}}','{"tool":"stays.list_due","args":{},"shell":"x"}','{"tool":"stays.list_due","tool":"checkout","args":{}}','```json {} ```']:
      with self.assertRaises(p.Invalid): p.read_intent(v)
 def test_read_render_exact(self):
    rows=[{"room":"07","readiness":"OCCUPIED","overdue":True},{"room":"09","readiness":"READY","overdue":False}]
    self.assertEqual(p.render_read("rooms.list_available",rows),["09"])
    self.assertEqual(p.render_read("stays.list_due",rows),["07"])

class FinancialStay(unittest.TestCase):
 def test_checkout_requires_settled_native_invoice(self):
    p.require_settled_checkout(True,1,"0.00")
    class NativeDocStatus(int): pass
    p.require_settled_checkout(True,NativeDocStatus(1),"0.00")
    for status in (True,False,"1",1.0,NativeDocStatus(0),NativeDocStatus(2)):
      with self.assertRaises(p.Conflict): p.require_settled_checkout(True,status,"0.00")
    for case in [(False,0,"0"),(True,0,"0"),(True,2,"0"),(True,1,"0.01"),(True,1,"-0.01")]:
      with self.assertRaises(p.Conflict): p.require_settled_checkout(*case)
 def test_no_unpriced_extension_after_billing(self):
    p.require_unbilled_extension(None)
    with self.assertRaises(p.Conflict): p.require_unbilled_extension("INV-1")
