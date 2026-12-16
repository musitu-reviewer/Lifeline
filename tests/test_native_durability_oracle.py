"""Unit checks of the qualification harness, not native DB evidence."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace, ModuleType
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('native_durability', Path(__file__).resolve().parents[1] / 'ci/native_durability.py')
durability = importlib.util.module_from_spec(spec)
spec.loader.exec_module(durability)


class NativeDurabilityOracle(unittest.TestCase):
    def setUp(self):
        self.counts = {'Sales Invoice': 1, 'Payment Entry': 1, 'GL Entry': 4,
                       'Payment Ledger Entry': 2, 'Lifeline Stay': 1,
                       'Lifeline Command': 4, 'Lifeline Receipt Intent': 1,
                       'Lifeline Shift': 1, 'Lifeline Shift Payment': 1,
                       'Lifeline Alert': 0}
        self.frappe = SimpleNamespace(
            conf={'lifeline_accounting_fixture': {'company': durability.COMPANY,
                  'cash_account': 'Cash USD', 'receivable_account': 'Receivable USD',
                  'income_account': 'Income USD'}},
            db=SimpleNamespace(count=lambda name, filters=None: self.counts[name]),
            get_doc=lambda doctype, name: SimpleNamespace(payment='PAY-1', copy_no=0))
        self.state = {'invoice': {'invoice_id': 'INV-1'},
                      'payment': {'payment_id': 'PAY-1', 'receipt_intent_id': 'R-1'}}
        self.native = ModuleType('lifeline_hospitality.native_financial_evidence')
        self.native.verify_voucher = Mock(return_value={'classification': 'synthetic GL'})
        self.native.verify_receivable = Mock(return_value={'classification': 'synthetic PLE'})

    def verify(self):
        with patch.dict(sys.modules, {self.native.__name__: self.native}):
            return durability.verify(self.frappe, self.state)

    def test_verify_includes_independent_payment_ledger_oracle(self):
        result = self.verify()
        self.native.verify_receivable.assert_called_once_with('INV-1', '1500',
            [{'payment_id': 'PAY-1', 'amount_minor': '1500'}], '0')
        self.assertEqual(result['payment_ledger'], {'classification': 'synthetic PLE'})

    def test_rejects_unexpected_persisted_counts_not_just_changes_after_restart(self):
        for table in ('GL Entry', 'Payment Ledger Entry', 'Lifeline Command',
                      'Lifeline Shift Payment', 'Lifeline Alert'):
            with self.subTest(table=table):
                self.counts[table] += 1
                try:
                    with self.assertRaisesRegex(ValueError, 'Unexpected fixed fixture counts'):
                        self.verify()
                finally:
                    self.counts[table] -= 1

    def test_payment_ledger_mismatch_prevents_durability_pass(self):
        self.native.verify_receivable.side_effect = ValueError('Allocation mismatch')
        with self.assertRaisesRegex(ValueError, 'Allocation mismatch'):
            self.verify()
