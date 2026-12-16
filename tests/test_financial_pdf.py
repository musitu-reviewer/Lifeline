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
    def test_both_renderers_wrong_cannot_satisfy_oracle_by_substring(self):
        for actual,required in [('USD 115.00','15.00'),('USD -15.00','15.00'),('USD (15.00)','15.00'),('USD 15.001','15.00'),('USD 1,015.00','15.00'),('Invoice ACC-SINV-00010','ACC-SINV-0001'),('Invoice ACC-SINV-0001-extra','ACC-SINV-0001')]:
            with self.subTest(actual=actual,required=required):
                result=pdf.compare(doc([actual]),doc([actual]),[required])
                self.assertEqual(set(result['failures']),{'reference_required_term_1','candidate_required_term_1'})
                self.assertFalse(result['pass'])
    def test_whitespace_normalized_whole_terms_still_pass(self):
        value=doc(['Invoice ACC-SINV-0001\nUSD 15.00'])
        self.assertTrue(pdf.compare(value,value,['ACC-SINV-0001','USD   15.00','15.00'])['pass'])
