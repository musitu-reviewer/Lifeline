"""Evidence inventories bind actual files to a specific CI job, not release approval."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'ci' / 'qualification_manifest.py'

class QualificationManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'foundation-evidence'
        self.root.mkdir()
        (self.root / 'native.json').write_text('{"status":"PASS_SCOPED"}\n')
        self.env = {**os.environ, 'CI_PROJECT_ID':'90373863',
                    'CI_PIPELINE_ID':'42', 'CI_JOB_ID':'99',
                    'CI_JOB_NAME':'fixture', 'CI_COMMIT_SHA':'a'*40}

    def run_manifest(self, mode, **env):
        return subprocess.run([sys.executable, str(SCRIPT), mode, str(self.root)],
                              env={**self.env, **env}, capture_output=True, text=True)

    def test_exact_job_identity_and_file_readback(self):
        made = self.run_manifest('create')
        self.assertEqual(made.returncode, 0, made.stderr)
        path = self.root.parent / 'qualification-manifests' / 'fixture.json'
        self.assertTrue(path.is_file(), 'Successful qualification evidence must have a manifest')
        manifest = json.loads(path.read_text())
        self.assertEqual(manifest['commit_sha'], 'a'*40)
        self.assertEqual(manifest['job_id'], '99')
        self.assertEqual(manifest['files'][0]['path'], 'native.json')
        self.assertIs(manifest['release_authorized'], False)
        self.assertEqual(self.run_manifest('verify').returncode, 0)
        self.assertNotEqual(self.run_manifest('verify', CI_JOB_ID='100').returncode, 0)
        (self.root / 'native.json').write_text('changed')
        self.assertNotEqual(self.run_manifest('verify').returncode, 0)

    def test_extra_file_and_symlink_rejected(self):
        self.assertEqual(self.run_manifest('create').returncode, 0)
        (self.root / 'extra.log').write_text('unexpected')
        self.assertNotEqual(self.run_manifest('verify').returncode, 0)
        (self.root / 'extra.log').unlink()
        (self.root / 'link').symlink_to(self.root / 'native.json')
        self.assertNotEqual(self.run_manifest('verify').returncode, 0)

    def test_distinct_job_manifests_do_not_overwrite_when_artifacts_merge(self):
        self.assertEqual(self.run_manifest('create').returncode, 0)
        (self.root / 'native.json').unlink()
        (self.root / 'unit.log').write_text('OK')
        self.assertEqual(self.run_manifest('create', CI_JOB_NAME='unit', CI_JOB_ID='100').returncode, 0)
        manifests = self.root.parent / 'qualification-manifests'
        self.assertEqual({x.name for x in manifests.iterdir()}, {'fixture.json', 'unit.json'})
        self.assertEqual(json.loads((manifests / 'fixture.json').read_text())['files'][0]['path'], 'native.json')

    def test_merged_evidence_matches_all_job_manifests(self):
        self.assertEqual(self.run_manifest('create').returncode, 0)
        native = (self.root / 'native.json').read_bytes()
        (self.root / 'native.json').unlink()
        (self.root / 'unit.log').write_text('OK')
        self.assertEqual(self.run_manifest('create', CI_JOB_NAME='unit', CI_JOB_ID='100').returncode, 0)
        (self.root / 'native.json').write_bytes(native)
        spec = importlib.util.spec_from_file_location('qualification_manifest', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        expected = {'fixture':'foundation-evidence', 'unit':'foundation-evidence'}
        identity = {'project_id':'90373863', 'pipeline_id':'42', 'commit_sha':'a'*40}
        self.assertEqual(module.verify_merged(self.root.parent, expected, identity), 2)
        (self.root / 'unit.log').write_text('changed')
        with self.assertRaises(ValueError):
            module.verify_merged(self.root.parent, expected, identity)
        (self.root / 'unit.log').write_text('OK')
        manifest = self.root.parent / 'qualification-manifests' / 'unit.json'
        data = json.loads(manifest.read_text()); data['pipeline_id'] = '43'
        manifest.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            module.verify_merged(self.root.parent, expected, identity)

    def test_missing_identity_and_empty_directory_rejected(self):
        self.assertNotEqual(self.run_manifest('create', CI_COMMIT_SHA='').returncode, 0)
        (self.root / 'native.json').unlink()
        self.assertNotEqual(self.run_manifest('create').returncode, 0)

if __name__ == '__main__':
    unittest.main()
