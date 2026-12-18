"""Exercise encrypted Restic custody with actual disposable local repository."""
import hashlib
import os
import pathlib
import tempfile
import unittest
try:
    from b2_runtime_custody import backup_canary, restore_canary, restic_command
except ImportError:
    backup_canary=restore_canary=restic_command=None

class Custody(unittest.TestCase):
    def test_authenticated_backup_then_restore_without_source(self):
        self.assertTrue(callable(backup_canary) and callable(restore_canary),"Encrypted custody implementation absent")
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            repo=root/"repository"
            env={"PATH":os.environ["PATH"],"HOME":d,"RESTIC_REPOSITORY":str(repo),"RESTIC_PASSWORD":"synthetic-only-"+os.urandom(32).hex()}
            command=lambda *args: restic_command(env,*args)
            command("init")
            receipt=backup_canary(command)
            self.assertEqual(receipt["encrypted_backup"],"PASS")
            self.assertFalse(receipt["release_authorized"])
            self.assertEqual(restore_canary(command,receipt)["authenticated_restore"],"PASS")
            self.assertEqual(restore_canary(command,receipt)["source_inputs_required"],False)
            with self.assertRaises(ValueError):
                restore_canary(command,dict(receipt,payload_sha256="0"*64))
            with self.assertRaises(ValueError):
                restore_canary(lambda *args: restic_command({**env,"RESTIC_PASSWORD":"wrong"},*args),receipt)

if __name__=="__main__":unittest.main()
