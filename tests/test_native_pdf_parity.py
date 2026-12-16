"""Regression for the recovered native PDF manifest gate, using actual PDFs."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'ci'))
import native_pdf_parity as probe
from pdf_extraction_probe import pdf_bytes


class NativePdfManifest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = pathlib.Path(self.tmp.name)
        self.args = SimpleNamespace(work=self.work)

    def manifest(self, rows):
        (self.work / 'manifest.json').write_text(json.dumps(rows))

    def test_empty_manifest_must_not_pass(self):
        self.manifest([])
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                probe.compare(self.args)
            except ValueError:
                return
            except SystemExit as e:
                self.assertNotEqual(e.code, 0, "Incomplete manifest was accepted")
            else:
                self.fail("Incomplete manifest was accepted")

    def test_partial_manifest_must_not_pass(self):
        for suffix in ('reference', 'candidate'):
            (self.work / f'invoice-{suffix}.pdf').write_bytes(pdf_bytes(['Invoice TEST-01 USD 15.00']))
        self.manifest([{'label':'invoice','required':['TEST-01','15.00'],'reference_sha256':probe.sha(self.work/'invoice-reference.pdf')}])
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                probe.compare(self.args)
            except ValueError:
                return
            except SystemExit as e:
                self.assertNotEqual(e.code, 0, "Incomplete manifest was accepted")
            else:
                self.fail("Incomplete manifest was accepted")

    def complete(self):
        fixtures = {'invoice':('Invoice TEST-01 USD 15.00',['TEST-01','15.00']),
                    'payment':('Payment TEST-02 USD 15.00',['TEST-02','15.00']),
                    'receipt':('Payment TEST-02 USD 15.00 NOT FISCAL TEST OUTPUT ONLY',['TEST-02','15.00','NOT FISCAL','TEST OUTPUT ONLY'])}
        rows=[]
        for label,(text,terms) in fixtures.items():
            for suffix in ('reference','candidate'):
                (self.work/f'{label}-{suffix}.pdf').write_bytes(pdf_bytes([text]))
            rows.append({'label':label,'required':terms,'reference_sha256':probe.sha(self.work/f'{label}-reference.pdf')})
        self.manifest(rows)
        return rows

    def run_report(self, fn, expected):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as exc:
                fn(self.args)
        self.assertEqual(exc.exception.code,expected)
        result=json.loads(buf.getvalue())
        self.assertIs(result['release_authorized'],False)
        self.assertEqual(len(result['documents']),3)
        return result

    def test_complete_manifest_passes_and_reference_is_not_parity(self):
        self.complete()
        result=self.run_report(probe.verify_reference,0)
        self.assertEqual(result['candidate_renderer'],'NOT_RUN')
        self.assertTrue(result['all_pass'])
        result=self.run_report(probe.compare,0)
        self.assertTrue(result['all_pass'])
        self.assertEqual(result['visual_inspection'],'NOT_RUN')

    def test_duplicate_labels_rejected(self):
        rows=self.complete();rows[2]=rows[0];self.manifest(rows)
        with self.assertRaises(ValueError):probe.compare(self.args)

    def test_changed_reference_bytes_rejected(self):
        self.complete();(self.work/'invoice-reference.pdf').write_bytes(pdf_bytes(['Invoice TEST-01 USD 25.00']))
        with self.assertRaises(ValueError):probe.verify_reference(self.args)

    def test_equal_incorrect_reference_amount_fails_oracle(self):
        rows=self.complete()
        for suffix in ('reference','candidate'):
            (self.work/f'invoice-{suffix}.pdf').write_bytes(pdf_bytes(['Invoice TEST-01 USD 115.00']))
        rows[0]['reference_sha256']=probe.sha(self.work/'invoice-reference.pdf');self.manifest(rows)
        self.assertFalse(self.run_report(probe.verify_reference,1)['all_pass'])
        self.assertFalse(self.run_report(probe.compare,1)['all_pass'])

    def test_payment_page_count_difference_fails_parity(self):
        self.complete();(self.work/'payment-candidate.pdf').write_bytes(pdf_bytes(['Payment TEST-02','USD 15.00']))
        result=self.run_report(probe.compare,1)
        self.assertIn('page_count',next(row['result']['failures'] for row in result['documents'] if row['document']=='payment'))

    def test_missing_candidate_fails_closed(self):
        self.complete();(self.work/'receipt-candidate.pdf').unlink()
        with self.assertRaises(ValueError):probe.compare(self.args)
