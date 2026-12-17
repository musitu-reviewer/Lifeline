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

    def test_complete_handoff_admits_only_accepted_pair(self):
        import json
        from archive_handoff import copy_archive,complete
        from test_delivery_archive_gate import DeliveryArchiveGate
        from stage_delivery_candidate import stage
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);source=root/'source';source.mkdir()
            target=root/'private';target.mkdir(mode=0o700)
            DeliveryArchiveGate().inputs(source)
            path=source/'runtime-package-rehearsal.json'
            report=json.loads(path.read_text())
            report['archive_config_and_layer_identity']='PASS'
            for name,h,s,i in (('runtime-image.tar.gz','archive_sha256','archive_bytes','image_id'),('tari-image.tar.gz','model_archive_sha256','model_archive_bytes','model_image_id')):
                copy_archive(source/name,target,report[h],report[s],report[i])
            path.write_text(json.dumps(dict(report,reimport_browser='NOT_RUN')))
            with self.assertRaises(ValueError):complete(target,source)
            self.assertFalse((target/path.name).exists())
            path.write_text(json.dumps(report))
            result=complete(target,source)
            self.assertEqual(result['archive_bytes_verified'],'PASS')
            self.assertEqual(result['encrypted_retention'],'NOT_RUN')
            self.assertFalse(result['release_authorized'])
            self.assertFalse(stage(target,root/'candidate.zip')['release_authorized'])
            with self.assertRaises(ValueError):complete(target,source)

    def test_actual_encrypted_handoff_restore(self):
        import json,os,subprocess
        from archive_handoff import copy_archive,complete
        from test_delivery_archive_gate import DeliveryArchiveGate
        from retain_runtime_pair import retain
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);source=root/'source';source.mkdir()
            target=root/'private';target.mkdir(mode=0o700)
            repository=root/'encrypted-repository';repository.mkdir(mode=0o700)
            key=root/'synthetic-key';key.write_text('synthetic-only-'+os.urandom(24).hex());key.chmod(0o600)
            env={'PATH':os.environ['PATH'],'HOME':str(root),'RESTIC_PASSWORD_FILE':str(key),'RESTIC_REPOSITORY':str(repository)}
            subprocess.run(['restic','init'],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            DeliveryArchiveGate().inputs(source)
            receipt=source/'runtime-package-rehearsal.json';report=json.loads(receipt.read_text())
            report['archive_config_and_layer_identity']='PASS';receipt.write_text(json.dumps(report))
            for name,h,s,i in (('runtime-image.tar.gz','archive_sha256','archive_bytes','image_id'),('tari-image.tar.gz','model_archive_sha256','model_archive_bytes','model_image_id')):
                copy_archive(source/name,target,report[h],report[s],report[i])
            complete(target,source)
            result=retain(target,repository,key)
            self.assertEqual(result['encrypted_snapshot_readback'],'PASS')
            self.assertEqual(result['restored_archive_bytes'],'PASS')
            self.assertEqual(result['app_image_id'],report['image_id'])
            self.assertEqual(result['model_image_id'],report['model_image_id'])
            self.assertFalse(result['release_authorized'])
