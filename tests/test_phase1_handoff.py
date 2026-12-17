import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'ci'))
from prepare_phase1_handoff import prepare, DOCUMENTS

class Handoff(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=pathlib.Path(tmp.name);self.source=self.root/'source';self.source.mkdir()
        self.output=self.root/'handoff.zip';self.commit='a'*64
        self.spec={'gates':[{'id':'G0','requirement':'Source','status':'OPEN'}], 'cases':[{'id':'SRC-01','gate':'G0','input':'Check source','expected':'Exact pin','status':'NOT_RUN'}]}
        for name in DOCUMENTS:
            p=self.source/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('Synthetic public document\n')
        self.write_spec()
    def write_spec(self):
        (self.source/'specification/acceptance.json').write_text(json.dumps(self.spec))
    def test_bundle_has_all_cases_and_no_release_claim(self):
        prepare(self.source,self.output,self.commit)
        with zipfile.ZipFile(self.output) as z:
            result=json.loads(z.read('acceptance-register.json'))
            self.assertEqual([c['id'] for c in result['cases']],['SRC-01'])
            self.assertEqual(result['cases'][0]['status'],'NOT_RUN')
            self.assertEqual(result['cases'][0]['expected'],'Exact pin')
            self.assertFalse(result['release_authorized'])
            manifest=json.loads(z.read('manifest.json'))
            self.assertEqual(manifest['source_commit'],self.commit)
            self.assertEqual(set(manifest['files']),set(z.namelist())-{'manifest.json'})
            for name,sha in manifest['files'].items():self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),sha)
    def test_no_extra_private_file_is_copied(self):
        (self.source/'secret.txt').write_text('PRIVATE SYNTHETIC FIXTURE')
        prepare(self.source,self.output,self.commit)
        with zipfile.ZipFile(self.output) as z:self.assertNotIn('secret.txt',z.namelist())
    def test_missing_document_rejects_without_output(self):
        (self.source/DOCUMENTS[0]).unlink()
        with self.assertRaises(ValueError):prepare(self.source,self.output,self.commit)
        self.assertFalse(self.output.exists())
    def test_symlink_rejected(self):
        p=self.source/DOCUMENTS[0];p.unlink();p.symlink_to(self.source/DOCUMENTS[1])
        with self.assertRaises(ValueError):prepare(self.source,self.output,self.commit)
    def test_duplicate_case_rejected(self):
        self.spec['cases']*=2;self.write_spec()
        with self.assertRaises(ValueError):prepare(self.source,self.output,self.commit)
    def test_unknown_gate_rejected(self):
        self.spec['cases'][0]['gate']='G99';self.write_spec()
        with self.assertRaises(ValueError):prepare(self.source,self.output,self.commit)
    def test_does_not_inherit_pass_from_spec(self):
        self.spec['cases'][0]['status']='PASS';self.write_spec()
        prepare(self.source,self.output,self.commit)
        with zipfile.ZipFile(self.output) as z:self.assertEqual(json.loads(z.read('acceptance-register.json'))['cases'][0]['status'],'NOT_RUN')
    def test_existing_output_preserved(self):
        self.output.write_bytes(b'keep')
        with self.assertRaises(ValueError):prepare(self.source,self.output,self.commit)
        self.assertEqual(self.output.read_bytes(),b'keep')
    def test_deterministic_archive(self):
        prepare(self.source,self.output,self.commit)
        other=self.root/'other.zip';prepare(self.source,other,self.commit)
        self.assertEqual(self.output.read_bytes(),other.read_bytes())
    def test_invalid_commit_rejected(self):
        with self.assertRaises(ValueError):prepare(self.source,self.output,'main')

if __name__=='__main__':unittest.main()
