"""Recover an already encrypted runtime snapshot without writing another backup."""
import hashlib,json,os,pathlib,shutil,tempfile,unittest
from b2_runtime_pair import retain_pair
from b2_runtime_custody import restic_command
from test_delivery_archive_gate import DeliveryArchiveGate
try:
    from reconcile_b2_snapshot import reconcile
except ImportError:
    reconcile=None
class ExistingSnapshot(unittest.TestCase):
    def test_exact_snapshot_reconstructed_without_original_inputs_or_write(self):
        self.assertTrue(callable(reconcile),"Missing snapshot reconciliation")
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);source=root/"source";source.mkdir(mode=0o700)
            DeliveryArchiveGate().inputs(source)
            for p in source.iterdir():p.chmod(0o600)
            report=(source/"runtime-package-rehearsal.json").read_bytes()
            env={"PATH":os.environ["PATH"],"HOME":d,"RESTIC_REPOSITORY":str(root/"repo"),"RESTIC_PASSWORD":"synthetic-"+os.urandom(32).hex()}
            c=lambda *args:restic_command(env,*args)
            c("init")
            receipt=retain_pair(c,source,root/"scratch")
            shutil.rmtree(source)
            target=root/"restore";target.mkdir(mode=0o700)
            calls=[]
            def read(*args):
                calls.append(args[0]);return c(*args)
            recovered,result=reconcile(read,report,target,"123")
            self.assertEqual(recovered["snapshot_id"],receipt["snapshot_id"])
            self.assertEqual(recovered["package_sha256"],receipt["package_sha256"])
            self.assertEqual(result["archive_identity"],"PASS")
            self.assertEqual(set(calls),{"snapshots","restore"})
            self.assertFalse(recovered["release_authorized"])
            bad=root/"bad";bad.mkdir(mode=0o700)
            altered=json.loads(report);altered["archive_sha256"]="0"*64
            with self.assertRaises(ValueError):reconcile(read,json.dumps(altered).encode(),bad,"123")
            self.assertFalse(list(bad.iterdir()))
if __name__=="__main__":unittest.main()
