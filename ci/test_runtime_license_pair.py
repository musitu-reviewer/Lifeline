import hashlib,json,pathlib,tempfile,unittest
from runtime_license_pair import review_pair

class TestPair(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.app='sha256:'+'a'*64; self.model='sha256:'+'b'*64
        self.put('runtime-image/image-id.txt',self.app)
        self.put('native-tari/model-runtime/image-id.txt',self.model)
        self.put('native-tari/image-identity.json',{'app_image_id':self.app,'model_sidecar_image_id':self.model})
        self.put('native-tari/model-runtime/report.json',{'image_id':self.model,'model_sha256':'c'*64,'server_sha256':'d'*64})
        for p,n in [('runtime-image/syft.json','application'),('native-tari/model-runtime/syft.json','model-runtime')]:
            self.put(p,{'artifacts':[{'name':n,'version':'1','type':'deb','licenses':['MIT']}]})
        self.bind()
    def put(self,path,data):
        p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data if isinstance(data,str) else json.dumps(data))
    def bind(self):
        self.put('SHA256SUMS',''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(self.root).as_posix()+'\n' for p in sorted(self.root.rglob('*')) if p.is_file() and p.name!='SHA256SUMS'))
    def test_both_images_bound_without_approval(self):
        r=review_pair(self.root,self.app,self.model)
        self.assertEqual(r['application']['image_id'],self.app)
        self.assertEqual(r['model_sidecar']['image_id'],self.model)
        self.assertEqual(r['model_sidecar']['packages'][0]['name'],'model-runtime')
        self.assertFalse(r['redistribution_approved']);self.assertFalse(r['release_authorized'])
        self.assertEqual(r['model_payload_sha256'],'c'*64)
    def test_reject_mismatched_model_even_with_valid_manifest(self):
        self.put('native-tari/model-runtime/image-id.txt','sha256:'+'e'*64);self.bind()
        with self.assertRaises(ValueError):review_pair(self.root,self.app,self.model)
    def test_reject_tampered_model_sbom(self):
        self.put('native-tari/model-runtime/syft.json',{'artifacts':[]})
        with self.assertRaises(ValueError):review_pair(self.root,self.app,self.model)
    def test_reject_missing_model_inventory(self):
        (self.root/'native-tari/model-runtime/syft.json').unlink();self.bind()
        with self.assertRaises(ValueError):review_pair(self.root,self.app,self.model)

    def test_review_queue_preserves_occurrences_and_disagreements(self):
        def row(name,version,typ,licenses):
            return dict(name=name,version=version,type=typ,licenses=licenses)
        self.put('runtime-image/syft.json',{'artifacts':[
            row('shared','1','deb',['MIT']),row('shared','1','deb',['MIT']),
            row('shared','1','deb',[]),row('shared','2','deb',['MIT']),
            row('shared','1','python',['MIT'])]})
        self.put('native-tari/model-runtime/syft.json',{'artifacts':[
            row('shared','1','deb',['GPL-3.0-only'])]})
        self.bind()
        report=review_pair(self.root,self.app,self.model)
        q=report.get('review_queue',{})
        self.assertEqual(q.get('total_records'),6)
        self.assertEqual(q.get('unique_review_groups'),3)
        shared=next(x for x in q['groups'] if (x['ecosystem'],x['name'],x['version'])==('deb','shared','1'))
        self.assertEqual(shared['records_by_image'],{'application':3,'model_sidecar':1})
        self.assertEqual(shared['declaration_disagreement'],True)
        self.assertEqual(shared['priority'],'MISSING_OR_CONFLICTING_DECLARATIONS')
        self.assertEqual(sum(v['records'] for v in shared['variants']),4)
        self.assertEqual({tuple(v['declared_licenses']) for v in shared['variants']},{('MIT',),(),('GPL-3.0-only',)})
        self.assertFalse(report['redistribution_approved'])

    def test_review_queue_does_not_clear_consistent_permissive_declarations(self):
        report=review_pair(self.root,self.app,self.model)
        q=report.get('review_queue',{})
        self.assertEqual(q.get('total_records'),2)
        self.assertEqual(q.get('unique_review_groups'),2)
        self.assertTrue(all(x['priority']=='NOTICE_REVIEW_REQUIRED' for x in q['groups']))
        self.assertTrue(all(x['source_license_text_review']=='NOT_RUN' for x in q['groups']))

if __name__=='__main__':unittest.main()
