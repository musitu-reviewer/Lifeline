"""Exercise the original verifier with a self-contained synthetic Git corpus.

Historical attestation is a separate gate: run ci/verify_recovered_source.py
against the original GitLab history with its unchanged production constants.
A public GitHub snapshot cannot attest the original unredacted bytes.
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'ci/verify_recovered_source.py'


class SourceRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = pathlib.Path(self.tmp.name)
        paths = ['START_HERE.md'] + [f'source/file-{i:02}.txt' for i in range(67)]
        records = {}
        for name in paths:
            p = self.repo / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(('synthetic fixture: ' + name + '\n').encode())
            records[name] = hashlib.sha256(p.read_bytes()).hexdigest()
        manifest = json.dumps({'files': records}, sort_keys=True).encode()
        (self.repo / 'TRANSFER_MANIFEST.json').write_bytes(manifest)
        self.manifest_digest = hashlib.sha256(manifest).hexdigest()
        self.git('init', '-q', '--object-format=sha1')
        self.git('config', 'user.email', 'test@example.test')
        self.git('config', 'user.name', 'Recovery test')
        self.baseline = self.commit('synthetic immutable baseline')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, text=True, stderr=subprocess.STDOUT)

    def commit(self, message):
        self.git('add', '--all')
        self.git('commit', '-qm', message)
        return self.git('rev-parse', 'HEAD').strip()

    def run_verify(self, ref):
        # Override the root and manifest digest only inside a disposable test
        # process. The production command still uses the historical constants.
        wrapper = '''import importlib.util, pathlib, sys
spec = importlib.util.spec_from_file_location('verifier', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.ROOT = pathlib.Path(sys.argv[2])
module.MANIFEST_SHA256 = sys.argv[3]
sys.argv = [sys.argv[1], '--baseline', sys.argv[4]]
module.main()
'''
        return subprocess.run([sys.executable, '-c', wrapper, str(SCRIPT), str(self.repo), self.manifest_digest, ref], text=True, capture_output=True)

    def test_explicit_immutable_commit_without_tag(self):
        result = self.run_verify(self.baseline)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads((self.repo / 'foundation-evidence/source-integrity.json').read_text())
        self.assertEqual(report['source_files_verified'], 68)
        self.assertEqual(report['baseline_commit'], self.baseline)
        self.assertIs(report['release_authorized'], False)

    def test_changed_source_rejected(self):
        (self.repo / 'START_HERE.md').write_text('changed\n')
        result = self.run_verify(self.commit('changed source'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('START_HERE.md', result.stderr)

    def test_manifest_change_rejected(self):
        p = self.repo / 'TRANSFER_MANIFEST.json'
        p.write_bytes(p.read_bytes() + b'\n')
        result = self.run_verify(self.commit('changed manifest'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Transfer manifest hash mismatch', result.stderr)

    def test_unexpected_path_rejected(self):
        (self.repo / 'extra.txt').write_text('unexpected\n')
        result = self.run_verify(self.commit('unexpected path'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Unexpected baseline source inventory', result.stderr)

    def test_moving_ref_rejected(self):
        result = self.run_verify('HEAD')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Exact Git commit SHA required', result.stderr)
