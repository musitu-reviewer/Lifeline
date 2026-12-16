"""Independent count oracle for the synthetic split-tender interruption."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'ci'))
import native_durability as durability


class SplitInterruptionOracle(unittest.TestCase):
    def setUp(self):
        self.before = {
            'Sales Invoice': 1, 'Payment Entry': 0, 'GL Entry': 2,
            'Payment Ledger Entry': 1, 'Lifeline Stay': 1,
            'Lifeline Command': 3, 'Lifeline Receipt Intent': 0,
            'Lifeline Shift': 1, 'Lifeline Shift Payment': 0,
            'Lifeline Alert': 0,
        }
        self.after = dict(self.before, **{
            'Payment Entry': 1, 'GL Entry': 4, 'Payment Ledger Entry': 2,
            'Lifeline Command': 4, 'Lifeline Receipt Intent': 1,
            'Lifeline Shift Payment': 1,
        })

    def verify(self, before, after, outstanding):
        check = getattr(durability, 'verify_split_boundary', None)
        self.assertTrue(callable(check), 'Independent split boundary oracle required')
        return check(before, after, outstanding)

    def test_exact_first_leg_and_remaining_receivable(self):
        self.assertEqual(self.verify(self.before, self.after, '1000'), {
            'Payment Entry': 1, 'GL Entry': 2, 'Payment Ledger Entry': 1,
            'Lifeline Command': 1, 'Lifeline Receipt Intent': 1,
            'Lifeline Shift Payment': 1,
        })

    def test_missing_or_extra_effects_fail(self):
        for field, value in [('Payment Entry', 2), ('GL Entry', 3),
                             ('Lifeline Receipt Intent', 0), ('Lifeline Shift Payment', 0),
                             ('Lifeline Command', 3), ('Lifeline Stay', 2)]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    self.verify(self.before, dict(self.after, **{field: value}), '1000')

    def test_wrong_outstanding_fails(self):
        for amount in ('0', '1500', '999'):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    self.verify(self.before, self.after, amount)

    def test_incomplete_counts_fail(self):
        incomplete = dict(self.after)
        del incomplete['Payment Ledger Entry']
        with self.assertRaises(ValueError):
            self.verify(self.before, incomplete, '1000')

    def test_unexpected_baseline_fails(self):
        before = dict(self.before, **{'Payment Entry': 1})
        after = dict(self.after, **{'Payment Entry': 2})
        with self.assertRaises(ValueError):
            self.verify(before, after, '1000')
