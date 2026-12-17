"""Scoped contract test: fake curl only at the HTTP boundary, never runtime evidence."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class BankingHTTPSMime(unittest.TestCase):
    def run_preflight(self, suffix, mime):
        script = (ROOT / 'ci/native-browser-host.sh').read_text()
        source = script.split('python3 - "$work" "$out/banking-entry-https.json" <<\'PY\'\n', 1)[1].split('\nPY\n', 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            work = pathlib.Path(directory)
            payload = b'/* synthetic asset */'
            path = '/assets/erpnext/banking/assets/example.' + suffix
            (work / 'banking-entry-assets.json').write_text(json.dumps({
                'classification': 'SCOPED_BANKING_ENTRY_ASSET_BYTES_NOT_RELEASE',
                'release_authorized': False,
                'assets': [{'path': path, 'sha256': hashlib.sha256(payload).hexdigest(), 'bytes': len(payload)}],
            }))
            curl = work / 'curl'
            curl.write_text('#!' + sys.executable + '\nimport pathlib,sys\n'
                            'a=sys.argv; pathlib.Path(a[a.index("-o")+1]).write_bytes(' + repr(payload) + ')\n'
                            'print(a[a.index("-w")+1].replace("%{http_code}","200").replace("%{content_type}",' + repr(mime) + '),end="")\n')
            curl.chmod(0o700)
            result = work / 'result.json'
            proc = subprocess.run([sys.executable, '-', str(work), str(result)], input=source,
                                  text=True, capture_output=True, cwd=ROOT,
                                  env={**os.environ, 'PATH': str(work) + os.pathsep + os.environ['PATH']}, timeout=10)
            return proc.returncode, json.loads(result.read_text())

    def test_wrong_mime_rejected_despite_exact_bytes(self):
        for suffix, mime in [('js', 'text/html'), ('css', 'text/plain')]:
            with self.subTest(suffix=suffix, mime=mime):
                code, report = self.run_preflight(suffix, mime)
                self.assertNotEqual(code, 0)
                self.assertEqual(report['direct_entry_assets'], 'FAIL')
                self.assertTrue(report['results'][0]['byte_identity'])
                self.assertFalse(report['results'][0]['mime_identity'])

    def test_valid_mime_and_exact_bytes_pass(self):
        for suffix, mime in [('js', 'application/javascript; charset=utf-8'), ('mjs', 'text/javascript'), ('css', 'text/css')]:
            with self.subTest(suffix=suffix, mime=mime):
                code, report = self.run_preflight(suffix, mime)
                self.assertEqual(code, 0)
                self.assertEqual(report['direct_entry_assets'], 'PASS')
                self.assertTrue(report['results'][0]['mime_identity'])
