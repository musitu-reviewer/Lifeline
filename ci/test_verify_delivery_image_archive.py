import gzip
import hashlib
import io
import json
import pathlib
import tarfile
import tempfile
import unittest
import zipfile
from verify_delivery_image_archive import verify, verify_stream


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def make_archive(path, *, wrong_layer=False, missing_layer=False, duplicate_manifest=False, compressed_layer=False, label="app", tag="lifeline-test:qualification"):
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode='w') as t:
        data = ('synthetic image layer '+label+'\n').encode()
        info = tarfile.TarInfo('fixture.txt')
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    layer = payload.getvalue()
    config = json.dumps({'os':'linux','architecture':'amd64','rootfs':{'type':'layers','diff_ids':[digest(layer)]}}, sort_keys=True).encode()
    identity = digest(config)
    name = 'blobs/sha256/' + identity.split(':')[1]
    actual = b'wrong layer' if wrong_layer else layer
    if compressed_layer:
        actual = gzip.compress(actual, mtime=0)
    layer_name = 'blobs/sha256/' + digest(actual).split(':')[1]
    manifest = json.dumps([{'Config':name,'RepoTags':[tag],'Layers':[layer_name]}]).encode()
    files = [(name,config), ('manifest.json',manifest)]
    if not missing_layer:
        files.append((layer_name,actual))
    if duplicate_manifest:
        files.append(('manifest.json',manifest))
    with tarfile.open(path, 'w:gz') as t:
        for n,b in files:
            info=tarfile.TarInfo(n); info.size=len(b); t.addfile(info,io.BytesIO(b))
    return identity


class ArchiveIdentityTest(unittest.TestCase):
    def test_valid_plain_and_gzip_layers(self):
        with tempfile.TemporaryDirectory() as d:
            for compressed in (False,True):
                with self.subTest(compressed=compressed):
                    p=pathlib.Path(d)/'image.tar.gz'
                    image=make_archive(p,compressed_layer=compressed)
                    self.assertEqual(verify(p,image)['image_id'],image)
    def test_rejects_wrong_image_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'image.tar.gz'; make_archive(p)
            with self.assertRaises(ValueError): verify(p,'sha256:'+'0'*64)
    def test_rejects_wrong_or_missing_layer(self):
        with tempfile.TemporaryDirectory() as d:
            for kw in ({'wrong_layer':True},{'missing_layer':True},{'duplicate_manifest':True}):
                with self.subTest(kw=kw):
                    p=pathlib.Path(d)/'image.tar.gz'; image=make_archive(p,**kw)
                    with self.assertRaises(ValueError): verify(p,image)
    def test_rejects_non_tar_even_if_hash_is_known(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'image.tar.gz'; p.write_bytes(b'not a docker image')
            with self.assertRaises(ValueError): verify(p,digest(p.read_bytes()))

    def test_verify_inside_staged_zip(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'image.tar.gz'; image=make_archive(p)
            package=pathlib.Path(d)/'candidate.zip'
            with zipfile.ZipFile(package,'w') as z: z.write(p,'image.tar.gz')
            with zipfile.ZipFile(package) as z, z.open('image.tar.gz') as member:
                self.assertEqual(verify_stream(member,image)['image_id'],image)
