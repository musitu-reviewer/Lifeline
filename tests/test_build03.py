import unittest
from lifeline_hospitality import policy as p
class Payment(unittest.TestCase):
 def test_partial(self):
    self.assertEqual(p.tender_plan("1500",[{"method":"CASH","amount_minor":"500"}]),([("CASH",500)],1000))
 def test_split(self):
    self.assertEqual(p.tender_plan("1500",[{"method":"CASH","amount_minor":"500"},{"method":"BANK_RECORDED","amount_minor":"1000"}]),([("CASH",500),("BANK_RECORDED",1000)],0))
 def test_invalid(self):
    for legs in [[],[{"method":"CASH","amount_minor":"1501"}],[{"method":"CASH","amount_minor":"0"}],[{"method":"CASH","amount_minor":"1.2"}],[{"method":"CARD","amount_minor":"500"}],[{"method":"CASH","amount_minor":"500","currency":"ZWG"}],[{"method":"CASH","amount_minor":"500"},{"method":"CASH","amount_minor":"500"}]]:
      with self.assertRaises(p.Invalid): p.tender_plan("1500",legs)
 def test_outstanding(self):
    p.verify_remaining("15.00",500,"10.00")
    for after in ["15.00","9.99","-1.00"]:
      with self.assertRaises(p.Conflict): p.verify_remaining("15.00",500,after)
class Printer(unittest.TestCase):
 def test_copy_and_currency(self):
    from lifeline_hospitality.receipt_format import raw_receipt
    s=raw_receipt("PAY-01","USD","1050",2,"CASH")
    self.assertIn(b"COPY 2",s)
    self.assertIn(b"USD 10.50",s)
    self.assertIn(b"NOT A FISCAL RECEIPT",s)
    expected = bytes([27,64])+b"LIFELINE SYNTHETIC\nCOPY 2\nNOT A FISCAL RECEIPT\nPayment:\nPAY-01\nUSD 10.50\nCASH\n\n\n"+bytes([29,86,0])
    self.assertEqual(s,expected)
 def test_no_injection(self):
    from lifeline_hospitality.receipt_format import raw_receipt
    for v in ["PAY\x1b@","PAY\nFAKE","PAY\x1bp","PAY\x00","PAY\rFAKE","PAY\\x1b@","PAY\\nFAKE","PAY\\x1bp","a"*129]:
      with self.assertRaises(p.Invalid): raw_receipt(v,"USD","100",0,"CASH")
 def test_recorded_transfer(self):
    from lifeline_hospitality.receipt_format import raw_receipt
    self.assertIn(b"NOT BANK VERIFIED",raw_receipt("PAY-2","USD","100",0,"BANK_RECORDED"))
class Rate(unittest.TestCase):
 def test_approved_snapshot(self):
    from lifeline_hospitality.tariff import snapshot
    self.assertEqual(snapshot({"name":"PRICE-1","item_code":"STAY","currency":"USD","selling":1,"buying":0,"price_list_rate":"15.00","valid_from":"2026-12-01","valid_upto":"2026-12-31"},"PRICE-1","STAY","2026-12-13")["amount_minor"],"1500")
 def test_wrong_currency_or_expired(self):
    from lifeline_hospitality.tariff import snapshot
    row={"name":"PRICE-1","item_code":"STAY","currency":"ZWG","selling":1,"buying":0,"price_list_rate":"15.00","valid_from":"2026-12-01","valid_upto":"2026-12-31"}
    with self.assertRaises(p.Invalid): snapshot(row,"PRICE-1","STAY","2026-12-13")
    row["currency"]="USD"
    with self.assertRaises(p.Invalid): snapshot(row,"PRICE-1","STAY","2027-01-01")

class Transport(unittest.TestCase):
 def test_admission(self):
    p.transport_admission("DISPATCHING","abc","abc","manager","manager",None)
    for case in [("PENDING","abc","abc","manager","manager",None),
                 ("DISPATCHING","abc","def","manager","manager",None),
                 ("DISPATCHING","abc","abc","cashier","manager",None),
                 ("DISPATCHING","abc","abc","manager","manager","2026-12-13 20:00:00")]:
      with self.assertRaises(p.Conflict): p.transport_admission(*case)

class LocalIntent(unittest.TestCase):
 def test_strict_local_read(self):
    import json
    from unittest.mock import patch
    from lifeline_hospitality.local_model import select
    payloads=[('{"tool":"rooms.list_available","args":{}}',"rooms.list_available"),('{"tool":"checkout","args":{}}',None),('{"tool":"rooms.list_available","tool":"checkout","args":{}}',None)]
    for raw,want in payloads:
      with patch("lifeline_hospitality.local_model.http.client.HTTPConnection") as conn:
        r=conn.return_value.getresponse.return_value;r.status=200
        r.read.return_value=json.dumps({"choices":[{"message":{"content":raw}}]}).encode()
        self.assertEqual(select("Show available rooms"),want)
        conn.assert_called_once_with("127.0.0.1",8088,timeout=5)
        conn.return_value.close.assert_called_once()
 def test_invalid_utterance_never_calls_http(self):
    from unittest.mock import patch
    from lifeline_hospitality.local_model import select
    with patch("lifeline_hospitality.local_model.http.client.HTTPConnection") as conn:
      for raw in ["", "x"*257, "room\nseven"]:
        with self.assertRaises(p.Invalid): select(raw)
      conn.assert_not_called()
