"""Deterministic checks for actual native ledger readback; no native runtime claim."""
import unittest
from lifeline_hospitality import policy

class FinancialEvidence(unittest.TestCase):
    def test_exact_posting_with_dual_currency(self):
        # Known synthetic oracle: USD base, approved 25 ZWG per USD.
        expected=[{'account':'Cash ZWG','account_currency':'ZWG','debit_minor':'100','credit_minor':'0','account_debit_minor':'2500','account_credit_minor':'0'},
                  {'account':'Receivable USD','account_currency':'USD','debit_minor':'0','credit_minor':'100','account_debit_minor':'0','account_credit_minor':'100'}]
        rows=[{'company':'Fixture','account':'Cash ZWG','account_currency':'ZWG','debit':'1.00','credit':'0','debit_in_account_currency':'25.00','credit_in_account_currency':'0'},
              {'company':'Fixture','account':'Receivable USD','account_currency':'USD','debit':'0','credit':'1.00','debit_in_account_currency':'0','credit_in_account_currency':'1.00'}]
        self.assertEqual(policy.verify_native_postings(rows,'Fixture',expected),{'base_debit_minor':'100','base_credit_minor':'100','accounts':2})
        rows[0]['debit_in_account_currency']='24.99'
        with self.assertRaises(policy.Conflict): policy.verify_native_postings(rows,'Fixture',expected)
    def test_refund_exact_reversal_with_no_unapproved_account(self):
        expected=[{'account':'Receivable USD','account_currency':'USD','debit_minor':'500','credit_minor':'0','account_debit_minor':'500','account_credit_minor':'0'},
                  {'account':'Cash USD','account_currency':'USD','debit_minor':'0','credit_minor':'500','account_debit_minor':'0','account_credit_minor':'500'}]
        rows=[{'company':'Fixture','account':'Receivable USD','account_currency':'USD','debit':'5.00','credit':'0','debit_in_account_currency':'5.00','credit_in_account_currency':'0'},
              {'company':'Fixture','account':'Cash USD','account_currency':'USD','debit':'0','credit':'5.00','debit_in_account_currency':'0','credit_in_account_currency':'5.00'}]
        self.assertEqual(policy.verify_native_postings(rows,'Fixture',expected)['base_debit_minor'],'500')
        rows.append({'company':'Fixture','account':'Unexpected','account_currency':'USD','debit':'0','credit':'0','debit_in_account_currency':'0','credit_in_account_currency':'0'})
        with self.assertRaises(policy.Conflict): policy.verify_native_postings(rows,'Fixture',expected)
    def test_refund_budget_prevents_over_refund(self):
        self.assertEqual(policy.refund_budget('1500',['300','200'],'1000','USD'),'0')
        for prior,new in [(['300','200'],'1001'),(['1600'],'1'),([], '0')]:
            with self.assertRaises(policy.Invalid): policy.refund_budget('1500',prior,new,'USD')
    def test_postings_wrong_company_or_unbalanced_or_invalid_precision(self):
        expected=[{'account':'Cash USD','account_currency':'USD','debit_minor':'100','credit_minor':'0','account_debit_minor':'100','account_credit_minor':'0'},
                  {'account':'Receivable USD','account_currency':'USD','debit_minor':'0','credit_minor':'100','account_debit_minor':'0','account_credit_minor':'100'}]
        rows=[{'company':'Fixture','account':'Cash USD','account_currency':'USD','debit':'1.00','credit':'0','debit_in_account_currency':'1.00','credit_in_account_currency':'0'},
              {'company':'Other','account':'Receivable USD','account_currency':'USD','debit':'0','credit':'1.00','debit_in_account_currency':'0','credit_in_account_currency':'1.00'}]
        with self.assertRaises(policy.Conflict): policy.verify_native_postings(rows,'Fixture',expected)
        rows[1]['company']='Fixture'; rows[1]['credit']='0.999'
        with self.assertRaises(policy.Invalid): policy.verify_native_postings(rows,'Fixture',expected)
        rows[1]['credit']='1.00'; expected[1]['credit_minor']='99'
        with self.assertRaises(policy.Invalid): policy.verify_native_postings(rows,'Fixture',expected)


class PaymentLedgerEvidence(unittest.TestCase):
    def fixture(self):
        common={"company":"Fixture","party_type":"Customer","party":"Guest","account":"Receivable","account_type":"Receivable","account_currency":"USD","against_voucher_type":"Sales Invoice","against_voucher_no":"INV-1","delinked":0}
        rows=[{**common,"voucher_type":"Sales Invoice","voucher_no":"INV-1","amount":"15.00","amount_in_account_currency":"15.00"},
              {**common,"voucher_type":"Payment Entry","voucher_no":"PAY-1","amount":"-5.00","amount_in_account_currency":"-5.00"},
              {**common,"voucher_type":"Payment Entry","voucher_no":"PAY-2","amount":"-10.00","amount_in_account_currency":"-10.00"}]
        payments=[{"payment_id":"PAY-1","amount_minor":"500"},{"payment_id":"PAY-2","amount_minor":"1000"}]
        return rows,payments
    def test_exact_partial_split_allocations(self):
        rows,payments=self.fixture()
        self.assertEqual(policy.verify_receivable_allocations(rows,"Fixture","Guest","Receivable","INV-1","1500",payments,"0")["active_allocation_rows"],3)
    def test_reject_wrong_reference_duplicate_sign_and_currency(self):
        for key,value in (("against_voucher_no","WRONG"),("party","Other"),("amount","5.00"),("amount_in_account_currency","-4.99"),("voucher_no","PAY-2"),("delinked",1)):
            rows,payments=self.fixture();rows[1][key]=value
            with self.assertRaises(policy.Conflict):policy.verify_receivable_allocations(rows,"Fixture","Guest","Receivable","INV-1","1500",payments,"0")
    def test_reject_inconsistent_expected_balance(self):
        rows,payments=self.fixture()
        with self.assertRaises(policy.Invalid):policy.verify_receivable_allocations(rows,"Fixture","Guest","Receivable","INV-1","1500",payments,"1")
