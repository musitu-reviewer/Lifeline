"""Exact rehearsal bytes must remain available to explicitly selected private custody."""
import hashlib
import pathlib
import tempfile
import unittest
from test_verify_delivery_image_archive import make_archive

class PrivateHandoff(unittest.TestCase):
    def test_exact_archive_handoff_and_refuse_overwrite(self):
        import importlib.util
        self.assertIsNotNone(importlib.util.find_spec('archive_handoff'),'Private archive handoff missing')
        import archive_handoff
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            src=root/'runtime-image.tar.gz'
            image=make_archive(src,label='app')
            target=root/'private';target.mkdir(mode=0o700)
            sha=hashlib.sha256(src.read_bytes()).hexdigest()
            result=archive_handoff.copy_archive(src,target,sha,src.stat().st_size,image)
            self.assertEqual((target/src.name).read_bytes(),src.read_bytes())
            self.assertEqual(result['sha256'],sha)
            self.assertFalse(result['release_authorized'])
            with self.assertRaises(ValueError):
                archive_handoff.copy_archive(src,target,sha,src.stat().st_size,image)
    def test_tampered_or_nonprivate_destination_rejected(self):
        import archive_handoff
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);src=root/'tari-image.tar.gz'
            image=make_archive(src,label='model')
            target=root/'private';target.mkdir(mode=0o700)
            sha=hashlib.sha256(src.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                archive_handoff.copy_archive(src,target,'0'*64,src.stat().st_size,image)
            self.assertEqual(list(target.iterdir()),[])
            target.chmod(0o755)
            with self.assertRaises(ValueError):
                archive_handoff.copy_archive(src,target,sha,src.stat().st_size,image)
            self.assertEqual(list(target.iterdir()),[])
