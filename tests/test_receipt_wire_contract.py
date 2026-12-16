"""Synthetic receipt byte contract; no physical printer or fiscal qualification."""
import unittest
from lifeline_hospitality import policy
from lifeline_hospitality.receipt_format import raw_receipt


class ReceiptWireContract(unittest.TestCase):
    def render(self, **changes):
        args=dict(payment='PAY-01',currency='USD',minor='1050',copy_no=0,method='CASH')
        args.update(changes)
        return raw_receipt(**args)

    def test_exact_original_bytes(self):
        self.assertEqual(self.render(),b'\x1b@LIFELINE SYNTHETIC\nORIGINAL TEST RECEIPT\nNOT A FISCAL RECEIPT\nPayment:\nPAY-01\nUSD 10.50\nCASH\n\n\n\x1dV\x00')

    def test_copy_is_explicitly_marked(self):
        out=self.render(copy_no=2)
        self.assertIn(b'\nCOPY 2\n',out)
        self.assertNotIn(b'ORIGINAL TEST RECEIPT',out)

    def test_recorded_bank_transfer_not_verified(self):
        self.assertIn(b'\nBANK_RECORDED\nNOT BANK VERIFIED\n',self.render(method='BANK_RECORDED'))

    def test_cash_not_bank_labelled(self):
        self.assertNotIn(b'NOT BANK VERIFIED',self.render())

    def test_single_minor_unit(self):
        self.assertIn(b'\nUSD 0.01\n',self.render(minor='1'))

    def test_currency_format(self):
        self.assertIn(b'\nZWG 10.50\n',self.render(currency='ZWG'))

    def test_maximum_candidate_amount(self):
        self.assertIn(b'\nUSD 10000000000.00\n',self.render(minor='1000000000000'))

    def test_long_payment_identifier_wraps_without_loss(self):
        payment='A'*32+'B'*32+'C'*32+'D'*32
        self.assertIn(b'\n'+b'\n'.join(payment[i:i+32].encode('ascii') for i in range(0,128,32))+b'\nUSD',self.render(payment=payment))

    def test_maximum_copy_number(self):
        self.assertIn(b'\nCOPY 9999\n',self.render(copy_no=9999))

    def test_zero_amount_rejected(self):
        with self.assertRaises(policy.Invalid): self.render(minor='0')

    def test_above_maximum_rejected(self):
        with self.assertRaises(policy.Invalid): self.render(minor='1000000000001')

    def test_noncanonical_amount_rejected(self):
        for value in ('01','1.00','-1',1,True):
            with self.subTest(value=value),self.assertRaises(policy.Invalid): self.render(minor=value)

    def test_unknown_currency_rejected(self):
        with self.assertRaises(policy.Invalid): self.render(currency='EUR')

    def test_unknown_tender_rejected(self):
        with self.assertRaises(policy.Invalid): self.render(method='CARD')

    def test_invalid_copy_number_rejected(self):
        for value in (-1,10000,True,'1'):
            with self.subTest(value=value),self.assertRaises(policy.Invalid): self.render(copy_no=value)

    def test_empty_and_oversized_identifier_rejected(self):
        for value in ('','A'*129):
            with self.subTest(value=value),self.assertRaises(policy.Invalid): self.render(payment=value)

    def test_line_control_identifier_rejected(self):
        for value in ('PAY\nFAKE','PAY\rFAKE','PAY\tFAKE'):
            with self.subTest(value=value),self.assertRaises(policy.Invalid): self.render(payment=value)

    def test_non_ascii_identifier_rejected(self):
        with self.assertRaises(policy.Invalid): self.render(payment='PAY-é')

    def test_printer_control_identifier_rejected(self):
        for value in ('PAY\x1b@','PAY\x00','PAY\x1dV','PAY\\x1b@'):
            with self.subTest(value=value),self.assertRaises(policy.Invalid): self.render(payment=value)

    def test_only_expected_control_bytes(self):
        out=self.render()
        self.assertEqual(out[:2],bytes([27,64]))
        self.assertEqual(out[-3:],bytes([29,86,0]))
        self.assertTrue(all(b==10 or 32<=b<=126 for b in out[2:-3]))
