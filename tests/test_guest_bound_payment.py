"""A balanced native payment must also belong to exactly one guest-bound folio."""
import copy
import unittest
from lifeline_hospitality import policy

class GuestBoundAllocation(unittest.TestCase):
    def setUp(self):
        self.payment={"docstatus":1,"payment_type":"Receive","party_type":"Customer","company":"Hotel","party":"Guest A","paid_from":"Receivable","paid_from_account_currency":"USD","paid_to_account_currency":"USD","paid_amount":15,"received_amount":15,"unallocated_amount":0,"difference_amount":0,"deductions":[],"references":[{"reference_doctype":"Sales Invoice","reference_name":"INV-A","allocated_amount":15}]}
        self.invoice={"name":"INV-A","docstatus":1,"company":"Hotel","customer":"Guest A","currency":"USD","debit_to":"Receivable"}
        self.stays=[{"name":"STAY-A","guest_customer":"Guest A","sales_invoice":"INV-A","state":"CHECKED_OUT"}]
    def check(self):
        fn=getattr(policy,"verify_guest_bound_payment",None)
        self.assertTrue(callable(fn),"Guest-bound payment verification absent")
        return fn(self.payment,self.invoice,self.stays,"Hotel","Receivable")
    def test_two_guests_can_be_reconciled_independently(self):
        self.assertEqual(self.check(),1500)
        self.payment["party"]="Guest B"
        self.invoice["customer"]="Guest B"
        self.stays[0]["guest_customer"]="Guest B"
        self.stays[0]["state"]="ACTIVE"
        self.assertEqual(self.check(),1500)
    def test_wrong_guest_duplicate_stay_or_unallocated_payment_denied(self):
        for case in ("party","invoice_customer","invoice_company","invoice_currency","invoice_cancelled","reference","reference_type","allocation","unallocated","difference","deduction","currency","no_stay","duplicate_stay","stay_invoice","invalid_stay","extra_reference"):
            with self.subTest(case=case):
                self.setUp()
                p,i,s=self.payment,self.invoice,self.stays
                if case=="party":p["party"]="Guest B"
                elif case=="invoice_customer":i["customer"]="Guest B"
                elif case=="invoice_company":i["company"]="Other Hotel"
                elif case=="invoice_currency":i["currency"]="EUR"
                elif case=="invoice_cancelled":i["docstatus"]=2
                elif case=="reference":p["references"][0]["reference_name"]="INV-B"
                elif case=="reference_type":p["references"][0]["reference_doctype"]="Journal Entry"
                elif case=="allocation":p["references"][0]["allocated_amount"]=14
                elif case=="unallocated":p["unallocated_amount"]=1
                elif case=="difference":p["difference_amount"]=1
                elif case=="deduction":p["deductions"]=[{"amount":1}]
                elif case=="currency":p["paid_to_account_currency"]="EUR"
                elif case=="no_stay":s.clear()
                elif case=="duplicate_stay":s.append(dict(s[0],name="STAY-B"))
                elif case=="stay_invoice":s[0]["sales_invoice"]="INV-B"
                elif case=="invalid_stay":s[0]["state"]="CANCELLED"
                elif case=="extra_reference":p["references"].append(copy.deepcopy(p["references"][0]))
                fn=getattr(policy,"verify_guest_bound_payment",None)
                self.assertTrue(callable(fn),"Guest-bound payment verification absent")
                with self.assertRaises((policy.Invalid,policy.Conflict)):self.check()
if __name__=="__main__":unittest.main()
