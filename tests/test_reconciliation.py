"""Deterministic receipt/shift reconciliation: no real ERPNext execution claimed."""
import unittest
from lifeline_hospitality import reconciliation, policy


def row(name='PE-1', **changes):
    data = dict(payment=name, currency='USD', received='15.00',
                unallocated='0.00', originals=1, shift_links=1,
                scoped_shift_links=1)
    data.update(changes)
    return data


class ReconciliationTests(unittest.TestCase):
    def test_clean_payment_has_no_findings(self):
        self.assertEqual(reconciliation.reconcile_receipts([row()]), [])

    def test_missing_and_duplicate_originals_are_distinct(self):
        self.assertEqual(reconciliation.reconcile_receipts([
            row('PE-2', originals=2), row('PE-1', originals=0)]), [
            {'payment':'PE-1','currency':'USD','code':'MISSING_ORIGINAL_RECEIPT'},
            {'payment':'PE-2','currency':'USD','code':'DUPLICATE_ORIGINAL_RECEIPT'}])

    def test_unallocated_is_not_automatically_lost_revenue(self):
        self.assertEqual(reconciliation.reconcile_receipts([
            row(unallocated='2.50')]), [
            {'payment':'PE-1','currency':'USD','code':'UNALLOCATED_RECEIPT_REVIEW','amount_minor':'250'}])

    def test_shift_scope_and_missing_link(self):
        self.assertEqual(reconciliation.reconcile_receipts([
            row('PE-1', shift_links=0, scoped_shift_links=0),
            row('PE-2', scoped_shift_links=0)]), [
            {'payment':'PE-1','currency':'USD','code':'MISSING_SHIFT_LINK'},
            {'payment':'PE-2','currency':'USD','code':'SHIFT_SCOPE_MISMATCH'}])

    def test_reject_duplicate_payment_and_invalid_native_values(self):
        cases = [[row(), row()], [row(currency='EUR')],
                 [row(unallocated='15.01')], [row(received='0.001')],
                 [row(originals=True)], [row(shift_links=1,scoped_shift_links=2)]]
        for rows in cases:
            with self.subTest(rows=rows), self.assertRaises(policy.Invalid):
                reconciliation.reconcile_receipts(rows)

    def test_bounded_input_rejected_not_truncated(self):
        with self.assertRaises(policy.Invalid):
            reconciliation.reconcile_receipts([row('PE-'+str(i)) for i in range(1001)])


if __name__ == '__main__':
    unittest.main()


class ReconciliationQueryTests(unittest.TestCase):
    def test_readback_filters_native_scope_and_excludes_marked_copies(self):
        import sqlite3
        # Exercise the exact SQL statement on a small relational fixture. This
        # establishes query behavior only, not MariaDB or ERPNext qualification.
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.executescript('''
            CREATE TABLE `tabPayment Entry` (name TEXT, paid_to_account_currency TEXT,
              paid_from_account_currency TEXT, received_amount TEXT, unallocated_amount TEXT,
              docstatus INTEGER, payment_type TEXT, party_type TEXT, company TEXT, party TEXT);
            CREATE TABLE `tabLifeline Receipt Intent` (payment TEXT, copy_no INTEGER);
            CREATE TABLE `tabLifeline Shift Payment` (payment TEXT, shift TEXT);
            CREATE TABLE `tabLifeline Shift` (name TEXT, company TEXT, cash_account TEXT);
            INSERT INTO `tabLifeline Shift` VALUES ('S1','Fixture','Cash'),('S2','Other','Cash');
            INSERT INTO `tabLifeline Receipt Intent` VALUES ('P1',0),('P1',1),('P3',0),('P3',0);
            INSERT INTO `tabLifeline Shift Payment` VALUES ('P1','S1'),('P3','S2');
        ''')
        base = ('USD','USD','15.00','0.00',1,'Receive','Customer','Fixture','Guest')
        entries = [('P1',*base),('P2',*base),('P3',*base),
                   ('draft',*base[:4],0,*base[5:]),
                   ('other-party',*base[:-1],'Other Guest'),
                   ('other-company',*base[:-2],'Other',base[-1]),
                   ('outgoing',*base[:5],'Pay',*base[6:])]
        conn.executemany('INSERT INTO `tabPayment Entry` VALUES (?,?,?,?,?,?,?,?,?,?)', entries)
        query = getattr(reconciliation, 'PAYMENT_QUERY', None)
        self.assertIsInstance(query, str, 'Native readback SQL must be independently executable')
        rows = [dict(r) for r in conn.execute(query.replace('%s','?'),('Cash','Fixture','Guest'))]
        self.assertEqual([r['payment'] for r in rows], ['P1','P2','P3'])
        self.assertEqual(reconciliation.reconcile_receipts(rows), [
            {'payment':'P2','currency':'USD','code':'MISSING_ORIGINAL_RECEIPT'},
            {'payment':'P2','currency':'USD','code':'MISSING_SHIFT_LINK'},
            {'payment':'P3','currency':'USD','code':'DUPLICATE_ORIGINAL_RECEIPT'},
            {'payment':'P3','currency':'USD','code':'SHIFT_SCOPE_MISMATCH'}])
