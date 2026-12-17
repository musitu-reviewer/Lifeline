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

    def test_restore_without_original_inputs_and_fail_closed_on_wrong_receipt(self):
        import shutil
        import retain_runtime_pair as module
        self.assertTrue(callable(getattr(module,'recover',None)), 'Independent recovery entry point missing')
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            inputs=root/'inputs'; inputs.mkdir(mode=0o700)
            repo=root/'repository'; repo.mkdir(mode=0o700)
            keys=root/'keys'; keys.mkdir(mode=0o700)
            target=root/'target'; target.mkdir(mode=0o700)
            key=keys/'synthetic'; key.write_text('synthetic-only-'+os.urandom(16).hex()); key.chmod(0o600)
            env={'PATH':os.environ['PATH'],'HOME':str(root),'RESTIC_PASSWORD_FILE':str(key),'RESTIC_REPOSITORY':str(repo)}
            subprocess.run(['restic','init'],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            DeliveryArchiveGate().inputs(inputs)
            receipt=retain(inputs,repo,key)
            shutil.rmtree(inputs)
            bad=dict(receipt,package_sha256='0'*64)
            with self.assertRaises(ValueError): module.recover(repo,key,bad,target/'wrong.zip')
            self.assertFalse((target/'wrong.zip').exists())
            wrong=keys/'wrong'; wrong.write_text('incorrect'); wrong.chmod(0o600)
            with self.assertRaises(ValueError): module.recover(repo,wrong,receipt,target/'wrong.zip')
            self.assertFalse((target/'wrong.zip').exists())
            restored=module.recover(repo,key,receipt,target/'recovered.zip')
            self.assertEqual(restored['restored_archive_bytes'],'PASS')
            self.assertEqual(restored['app_image_id'],receipt['app_image_id'])
            self.assertEqual(restored['model_image_id'],receipt['model_image_id'])
            self.assertEqual(module.digest(target/'recovered.zip'),receipt['package_sha256'])
            self.assertEqual((target/'recovered.zip').stat().st_mode & 0o077,0)
            self.assertFalse(restored['release_authorized'])
            with self.assertRaises(ValueError): module.recover(repo,key,receipt,target/'recovered.zip')
            self.assertEqual(module.digest(target/'recovered.zip'),receipt['package_sha256'])
