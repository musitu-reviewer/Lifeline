import importlib.util
import hashlib
import json
import pathlib
import unittest

path=pathlib.Path(__file__).resolve().parents[1]/'ci/resolve_native_images.py'

class ImageLock(unittest.TestCase):
    def load(self):
        spec=importlib.util.spec_from_file_location('native_image_lock',path)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        return mod
    def test_select_exact_amd64_manifest(self):
        m=self.load();digest='sha256:'+'a'*64
        index={'manifests':[{'digest':'sha256:'+'b'*64,'platform':{'os':'linux','architecture':'arm64'}},{'digest':digest,'platform':{'os':'linux','architecture':'amd64'}},{'digest':'sha256:'+'c'*64,'platform':{'os':'unknown','architecture':'unknown'}}]}
        self.assertEqual(m.select_amd64(index),digest)
        index['manifests'].append(index['manifests'][1])
        with self.assertRaises(ValueError):m.select_amd64(index)
    def test_manifest_bytes_match_digest(self):
        m=self.load();raw=json.dumps({'schemaVersion':2,'config':{'digest':'sha256:'+'a'*64},'layers':[]}).encode()
        d='sha256:'+hashlib.sha256(raw).hexdigest()
        self.assertEqual(m.verified_json(raw,d)['schemaVersion'],2)
        with self.assertRaises(ValueError):m.verified_json(raw+b' ',d)
