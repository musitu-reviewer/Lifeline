"""Actual local Restic regression for the same encrypted full-pair retention path."""
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from b2_runtime_custody import restic_command
from test_delivery_archive_gate import DeliveryArchiveGate
try:
    from b2_runtime_pair import retain_pair, recover_pair
except ImportError:
    retain_pair=recover_pair=None

class FullPair(unittest.TestCase):
    def test_valid_pair_restored_without_original_input(self):
        self.assertTrue(callable(retain_pair) and callable(recover_pair),"Full runtime retention contract absent")
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            source=root/"source";source.mkdir(mode=0o700)
            DeliveryArchiveGate().inputs(source)
            for p in source.iterdir():p.chmod(0o600)
            env={"PATH":os.environ["PATH"],"HOME":d,"RESTIC_REPOSITORY":str(root/"repository"),"RESTIC_PASSWORD":"synthetic-"+os.urandom(32).hex()}
            command=lambda *args:restic_command(env,*args)
            command("init")
            receipt=retain_pair(command,source,root/"scratch")
            self.assertEqual(receipt["encrypted_backup"],"PASS")
            self.assertFalse(receipt["release_authorized"])
            shutil.rmtree(source)
            target=root/"restored";target.mkdir(mode=0o700)
            result=recover_pair(command,receipt,target)
            self.assertEqual(result["archive_identity"],"PASS")
            self.assertFalse(result["source_inputs_required"])
            self.assertFalse(result["release_authorized"])
            self.assertEqual(set(p.name for p in target.iterdir()),{"internal-pair.zip"})
            bad=root/"bad";bad.mkdir(mode=0o700)
            with self.assertRaises(ValueError):
                recover_pair(command,dict(receipt,package_sha256="0"*64),bad)
            self.assertFalse(list(bad.iterdir()))
    def test_rejected_archive_never_reaches_backup(self):
        self.assertTrue(callable(retain_pair),"Full runtime retention contract absent")
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            source=root/"source";source.mkdir(mode=0o700)
            DeliveryArchiveGate().inputs(source,bogus=True)
            for p in source.iterdir():p.chmod(0o600)
            calls=[]
            def command(*args):calls.append(args);return b"{}"
            with self.assertRaises(ValueError):retain_pair(command,source,root/"scratch")
            self.assertFalse(any(x[0]=="backup" for x in calls))

if __name__=="__main__":unittest.main()
