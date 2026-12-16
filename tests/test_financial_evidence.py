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
