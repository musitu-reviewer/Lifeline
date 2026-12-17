import hashlib
import pathlib
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'ci'))
from verify_phase1_shadow_provenance import verify

VERSION='1:4.17.4-2ubuntu3.2'
IMAGE='sha256:'+'a'*64

class ExactPackageEvidence(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=pathlib.Path(tmp.name)
        self.proof=self.root/'shadow-provenance';self.proof.mkdir()
        self.put(self.root/'image-id.txt',IMAGE+'\n')
        self.put(self.proof/'image-id.txt',IMAGE+'\n')
        self.put(self.proof/'version.txt',VERSION+'\n')
        self.put(self.proof/'dpkg-verify-exit.txt','0\n')
        self.put(self.proof/'dpkg-verify.txt','')
        for p in ('passwd','login.defs'):
            sha=hashlib.sha256(p.encode()).hexdigest()
            self.put(self.proof/f'{p}-deb-sha256.txt',sha+'\n')
            self.put(self.proof/f'{p}-apt-metadata.txt',f'Package: {p}\nVersion: {VERSION}\nSource: shadow\nArchitecture: amd64\nSHA256: {sha}\n')
            md5='a'*32+'  usr/bin/synthetic-fixture\n'
            self.put(self.proof/f'{p}-download-md5sums.txt',md5)
            self.put(self.proof/f'{p}-installed-md5sums.txt',md5)
    def put(self,path,value):path.write_text(value)
    def test_exact_image_receipt_is_admitted_for_review(self):
        result=verify(self.root)
        self.assertEqual(result['image_id'],IMAGE)
        self.assertEqual(result['package_version'],VERSION)
        self.assertFalse(result['release_authorized'])
        self.assertEqual(set(result['packages']),{'passwd','login.defs'})
    def test_different_image_rejected(self):
        self.put(self.proof/'image-id.txt','sha256:'+'b'*64)
        with self.assertRaises(ValueError):verify(self.root)
    def test_changed_installed_manifest_rejected(self):
        self.put(self.proof/'passwd-installed-md5sums.txt','b'*32+'  usr/bin/synthetic-fixture\n')
        with self.assertRaises(ValueError):verify(self.root)
    def test_package_hash_mismatch_rejected(self):
        self.put(self.proof/'passwd-deb-sha256.txt','b'*64)
        with self.assertRaises(ValueError):verify(self.root)
    def test_integrity_output_rejected_even_when_exit_zero(self):
        self.put(self.proof/'dpkg-verify.txt','modified fixture\n')
        with self.assertRaises(ValueError):verify(self.root)
    def test_wrong_version_rejected(self):
        self.put(self.proof/'version.txt','1:4.17.4-2ubuntu3.1')
        with self.assertRaises(ValueError):verify(self.root)
    def test_missing_evidence_rejected(self):
        (self.proof/'passwd-apt-metadata.txt').unlink()
        with self.assertRaises(ValueError):verify(self.root)
    def test_wrong_package_metadata_rejected(self):
        f=self.proof/'passwd-apt-metadata.txt';f.write_text(f.read_text().replace('Package: passwd','Package: unrelated'))
        with self.assertRaises(ValueError):verify(self.root)
    def test_conflicting_metadata_rejected(self):
        f=self.proof/'passwd-apt-metadata.txt';original=f.read_text();f.write_text(original+'\n'+original.replace(hashlib.sha256(b'passwd').hexdigest(),'b'*64))
        with self.assertRaises(ValueError):verify(self.root)

if __name__=='__main__':unittest.main()
