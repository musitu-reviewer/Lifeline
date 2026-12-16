import importlib.util
import pathlib
import unittest

spec=importlib.util.spec_from_file_location('financial_pdf',pathlib.Path(__file__).resolve().parents[1]/'ci/verify_financial_pdf.py')
pdf=importlib.util.module_from_spec(spec);spec.loader.exec_module(pdf)

def doc(pages,sizes=None):return {'pages':pages,'sizes':sizes or [(595,842)]*len(pages)}

class FinancialPdf(unittest.TestCase):
    def test_same_financial_text_and_pagination(self):
        self.assertTrue(pdf.compare(doc(['Invoice 01  USD 15.00']),doc(['Invoice 01\nUSD 15.00'],[(597,842)]),['Invoice 01','USD 15.00'])['pass'])
    def test_amount_change_and_missing_term(self):
        result=pdf.compare(doc(['Invoice 01 USD 15.00']),doc(['Invoice 01 USD 15.01']),['USD 15.00'])
        self.assertFalse(result['pass']);self.assertIn('page_1_text',result['failures']);self.assertIn('candidate_required_term_1',result['failures'])
    def test_text_order_page_break_and_page_size(self):
        result=pdf.compare(doc(['Invoice 01','USD 15.00']),doc(['USD 15.00 Invoice 01'],[(599,842)]),['USD 15.00'])
        self.assertEqual(set(result['failures']),{'page_count','page_1_text','page_1_size'})
    def test_blank_pdf_or_unapproved_oracle_rejected(self):
        with self.assertRaises(ValueError):pdf.compare(doc(['']),doc(['']),['15.00'])
        with self.assertRaises(ValueError):pdf.compare(doc(['15.00']),doc(['15.00']),[])
