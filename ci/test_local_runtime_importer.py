"""A local internal importer must verify every byte before Docker mutation."""
import hashlib,json,pathlib,tempfile,unittest,zipfile
from stage_delivery_candidate import stage
from test_delivery_archive_gate import DeliveryArchiveGate
try:
    from local_runtime_importer import inspect_package, import_pair
except ImportError:
    inspect_package=import_pair=None

class LocalImporter(unittest.TestCase):
    def prepare(self,root):
        src=root/"source";src.mkdir()
        DeliveryArchiveGate().inputs(src,app_tag="lifeline-test-app:qualification",model_tag="lifeline-test-model:qualification")
        package=root/"internal-pair.zip"
        manifest=stage(src,package);package.chmod(0o600)
        receipt={"classification":"SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_NOT_RELEASE","encrypted_backup":"PASS","remote_archive_readback":"PASS","release_authorized":False,"snapshot_id":"a"*64,"package_bytes":package.stat().st_size,"package_sha256":hashlib.sha256(package.read_bytes()).hexdigest(),"app_image_id":manifest["app_image_id"],"model_image_id":manifest["model_image_id"],"archive_files":{k:manifest["files"][k] for k in ("runtime-image.tar.gz","tari-image.tar.gz")}}
        return package,receipt
    def test_verified_package_imports_exact_pair_only(self):
        self.assertTrue(callable(inspect_package) and callable(import_pair),"Local importer absent")
        with tempfile.TemporaryDirectory() as d:
            p,r=self.prepare(pathlib.Path(d))
            calls=[];images=set()
            def inventory():return {"images":set(images),"tags":set(),"containers":0,"volumes":0}
            def load(stream,image):
                self.assertTrue(stream.read(2)==b"\x1f\x8b")
                calls.append(image);images.add(image)
            result=import_pair(p,r,inventory,load)
            self.assertEqual(calls,[r["app_image_id"],r["model_image_id"]])
            self.assertEqual(result["exact_reimport"],"PASS_SCOPED")
            self.assertFalse(result["release_authorized"])
    def test_drift_and_existing_state_prevent_any_load(self):
        self.assertTrue(callable(inspect_package) and callable(import_pair),"Local importer absent")
        with tempfile.TemporaryDirectory() as d:
            p,r=self.prepare(pathlib.Path(d));calls=[]
            def load(*args):calls.append(args)
            clean={"images":set(),"tags":set(),"containers":0,"volumes":0}
            for changed in (dict(r,package_sha256="0"*64),dict(r,app_image_id="sha256:"+"0"*64),dict(r,release_authorized=True)):
                with self.assertRaises(ValueError):import_pair(p,changed,lambda:clean,load)
            for inv in (dict(clean,images={r["app_image_id"]}),dict(clean,tags={"lifeline-test-app:qualification"}),dict(clean,containers=1),dict(clean,volumes=1)):
                with self.assertRaises(ValueError):import_pair(p,r,lambda:inv,load)
            self.assertEqual(calls,[])
if __name__=="__main__":unittest.main()
