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

if __name__=='__main__':unittest.main()
