"""Synthetic encrypted custody acceptance; no customer secrets or runtime image publication."""
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from test_delivery_archive_gate import DeliveryArchiveGate
try:
    from retain_runtime_pair import retain
except ImportError:
    retain=None

class RetainedPair(unittest.TestCase):
    def test_actual_encrypted_backup_and_verified_restore(self):
        self.assertTrue(callable(retain),'Encrypted archive custody implementation missing')
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            inputs=root/'inputs'; inputs.mkdir(mode=0o700)
            repo=root/'repository'; repo.mkdir(mode=0o700)
            keys=root/'keys'; keys.mkdir(mode=0o700)
            key=keys/'synthetic-password'; key.write_text('synthetic-only-'+os.urandom(16).hex()); key.chmod(0o600)
            env={'PATH':os.environ['PATH'],'HOME':str(root),'RESTIC_PASSWORD_FILE':str(key),'RESTIC_REPOSITORY':str(repo)}
            subprocess.run(['restic','init'],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            DeliveryArchiveGate().inputs(inputs)
            result=retain(inputs,repo,key)
            self.assertEqual(result['encrypted_snapshot_readback'],'PASS')
            self.assertEqual(result['restored_archive_bytes'],'PASS')
            self.assertEqual(result['independent_host'],'NOT_RUN')
            self.assertFalse(result['release_authorized'])
            self.assertTrue((repo/'snapshots'/result['snapshot_id']).is_file())
            self.assertEqual(list(inputs.glob('*.zip')),[])
            wrong=keys/'wrong'; wrong.write_text('incorrect'); wrong.chmod(0o600)
            with self.assertRaises(ValueError): retain(inputs,repo,wrong)
            self.assertEqual(len(list((repo/'snapshots').iterdir())),1)
            with self.assertRaises(ValueError): retain(inputs,repo,repo/'config')
