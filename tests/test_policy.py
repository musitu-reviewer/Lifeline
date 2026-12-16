import unittest
from lifeline_hospitality.policy import *
from datetime import datetime, timezone
N="2026-12-13T12:00:00Z"
D="2026-12-13T15:00:00Z"
E="2026-12-13T16:00:00Z"
class PolicyTests(unittest.TestCase):
 def sample(self):
    return {"room":"07","state":"ACTIVE","revision":1,"started_at":N,"due_at":D}
 def test_amount_exact(self):
    self.assertEqual(amount("1500","USD"),1500)
    self.assertEqual(amount("0","ZWG"),0)
 def test_amount_invalid(self):
    for val in [1,True,1.2,"1.2","-1","01","1e3"," 1","1000000000001"]:
      with self.subTest(val=val),self.assertRaises(Invalid): amount(val,"USD")
    with self.assertRaises(Invalid): amount("1","ZWL")
 def test_timestamp(self):
    self.assertEqual(stamp("2026-12-13T14:00:00+02:00"),N)
    for v in ["2026-12-13T12:00:00","2026-12-13","invalid",None]:
      with self.subTest(v=v),self.assertRaises(Invalid): stamp(v)
 def test_fingerprint(self):
    self.assertEqual(fingerprint("EXTEND",{"room":"07","due":D}),fingerprint("EXTEND",{"due":D,"room":"07"}))
    self.assertNotEqual(fingerprint("EXTEND",{"due":D}),fingerprint("EXTEND",{"due":E}))
    self.assertNotEqual(fingerprint("EXTEND",{"due":D}),fingerprint("CHECKOUT",{"due":D}))
 def test_checkin(self):
    self.assertEqual(check_in("07",D,N),self.sample())
    with self.assertRaises(Invalid): check_in("07",N,N)
 def test_extension(self):
    s=self.sample(); result=extend(s,1,E,N)
    self.assertEqual(result,{**s,"revision":2,"due_at":E})
    self.assertEqual(s["revision"],1)
    with self.assertRaises(Conflict): extend(s,2,E,N)
    with self.assertRaises(Invalid): extend(s,1,D,N)
 def test_checkout(self):
    s=self.sample(); r=checkout(s,1,E)
    self.assertEqual(r["state"],"CHECKED_OUT")
    self.assertEqual(r["revision"],2)
    self.assertEqual(r["checked_out_at"],E)
    with self.assertRaises(Conflict): checkout(r,2,E)
 def test_alert(self):
    s=self.sample()
    self.assertIsNone(alert(s,N))
    a=alert(s,D)
    self.assertEqual(a["kind"],"OVERDUE")
    self.assertEqual(a["revision"],1)
    self.assertEqual(s["state"],"ACTIVE")
    self.assertEqual(a,alert(s,E))
    self.assertIsNone(alert(extend(s,1,E,N),D))
    self.assertIsNone(alert(checkout(s,1,D),E))
 def test_print_transition(self):
    self.assertEqual(print_transition("PENDING","DISPATCH"),"DISPATCHING")
    self.assertEqual(print_transition("DISPATCHING","DRIVER_ACK"),"DRIVER_ACCEPTED")
    self.assertEqual(print_transition("DISPATCHING","INTERRUPTED"),"UNKNOWN")
    self.assertEqual(print_transition("UNKNOWN","OPERATOR_CONFIRMS"),"PHYSICAL_CONFIRMED")
    self.assertEqual(print_transition("DRIVER_ACCEPTED","OPERATOR_CONFIRMS"),"PHYSICAL_CONFIRMED")
    with self.assertRaises(Conflict): print_transition("UNKNOWN","DISPATCH")
    with self.assertRaises(Conflict): print_transition("DRIVER_ACCEPTED","DISPATCH")
 def test_stale_stay_identity(self):
    s={**self.sample(),"stay_id":"second"}
    with self.assertRaises(Conflict): require_current_stay(s,"first",1)
    self.assertEqual(require_current_stay(s,"second",1),s)
    with self.assertRaises(Conflict): require_current_stay(s,"second",2)
 def test_revision_wire_format(self):
    self.assertEqual(parse_revision(1),1)
    self.assertEqual(parse_revision("1"),1)
    for v in [True,False,1.0,"01","1.0","0",0,-1,None,2147483647]:
      with self.subTest(v=v),self.assertRaises(Invalid): parse_revision(v)
 def test_native_minor_conversion(self):
    from decimal import Decimal
    self.assertEqual(native_minor(Decimal("15.00")),1500)
    self.assertEqual(native_minor("0.01"),1)
    self.assertEqual(native_minor("-1.50"),-150)
    for v in ["1.001","NaN","Infinity",None,True,"1e99",float("inf")]:
      with self.subTest(v=v),self.assertRaises(Invalid): native_minor(v)
 def test_gl_native_account_mapping(self):
    rows=[{"account":"AR","debit":"15.00","credit":"0","account_currency":"USD","company":"TEST"},
          {"account":"INCOME","debit":"0","credit":"15.00","account_currency":"USD","company":"TEST"}]
    self.assertEqual(verify_native_gl(rows,"TEST","AR","INCOME",1500),1500)
    for bad in [
      [{**rows[0],"account":"WRONG"},rows[1]],
      [rows[0],{**rows[1],"credit":"14.99"}],
      [rows[0],{**rows[1],"account_currency":"ZWG"}],
      [rows[0],{**rows[1],"company":"OTHER"}],
      [rows[0],{**rows[1],"debit":"1","credit":"16"}],
    ]:
      with self.assertRaises(Invalid): verify_native_gl(bad,"TEST","AR","INCOME",1500)
if __name__=="__main__": unittest.main()
