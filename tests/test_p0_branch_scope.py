"""Exercise only the actual scanner admission prefix; never invoke scanners."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'ci/p0-dual-scan.sh'


class P0BranchScope(unittest.TestCase):
    def test_exact_authorized_ci_refs_only(self):
        source = SCRIPT.read_text()
        prefix, marker, _ = source.partition('work=$(mktemp -d /tmp/lifeline-p0-scan.')
        self.assertTrue(marker, 'Scanner admission boundary missing')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / 'foundation-evidence'
            out.mkdir()
            for name in ('dpkg-inventory.tsv', 'p0-native.json'):
                (out / name).write_text('fixture\n')
            # Simulate the CI effective UID at this preflight-only boundary.
            bin_dir = root / 'bin'
            bin_dir.mkdir()
            uid = bin_dir / 'id'
            uid.write_text('#!/bin/sh\nprintf "0\\n"\n')
            uid.chmod(0o700)
            env = {**os.environ, 'PATH':str(bin_dir)+':'+os.environ['PATH'],
                   'CI':'true', 'CI_PROJECT_ID':'90373863'}
            def run(ref, **overrides):
                return subprocess.run(['bash','-c',prefix], cwd=root,
                    env={**env,'CI_COMMIT_REF_NAME':ref,**overrides},
                    capture_output=True, text=True).returncode
            self.assertEqual(run('integration/hospitality-v4-gitlab-recovery-20261216'),0)
            self.assertEqual(run('qualification/p2-scoped-evidence-20261216'),0)
            self.assertEqual(run('qualification/hospitality-v4-integrated-20-gates-20261216'),0)
            self.assertNotEqual(run('qualification/hospitality-v4-integrated-20-gates-20261216-extra'),0)
            for ref in ('main','qualification/p2-scoped-evidence-20261216-extra',''):
                self.assertNotEqual(run(ref),0)
            self.assertNotEqual(run('qualification/p2-scoped-evidence-20261216',CI='false'),0)
            self.assertNotEqual(run('qualification/p2-scoped-evidence-20261216',CI_PROJECT_ID='1'),0)
