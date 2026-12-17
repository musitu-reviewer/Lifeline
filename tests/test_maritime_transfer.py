import hashlib,json,pathlib,tempfile,unittest,zipfile
from ci.verify_maritime_transfer import verify_transport

class MaritimeTransportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name); self.zip=self.root/'candidate.zip'
        self.app='sha256:'+'a'*64; self.model='sha256:'+'b'*64
        self.files={'runtime-image.tar.gz':b'app-fixture','tari-image.tar.gz':b'model-fixture','NOTICE.txt':b'unreviewed-notice','accepted-evidence-SHA256SUMS':b'accepted-manifest'}
        h=lambda b:hashlib.sha256(b).hexdigest()
        self.report={'classification':'SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE','release_authorized':False,'distribution_rights':'REVIEW_REQUIRED','image_id':self.app,'model_image_id':self.model,'archive_sha256':h(self.files['runtime-image.tar.gz']),'archive_bytes':len(self.files['runtime-image.tar.gz']),'model_archive_sha256':h(self.files['tari-image.tar.gz']),'model_archive_bytes':len(self.files['tari-image.tar.gz']),'accepted_evidence_manifest_sha256':h(self.files['accepted-evidence-SHA256SUMS'])}
        self.report.update(archive_integrity='PASS',same_daemon_reimport='PASS',original_image_registration_absent_before_load=True,reimport_financial_requests=400)
        self.report.update({k:'PASS' for k in ('model_payload_readback','model_offline_inference','fresh_synthetic_native_installation','reimport_database_restore','reimport_attachment_restore','reimport_financial_print','reimport_banking','reimport_scheduler_lifecycle','reimport_browser','reimport_flow_daemon','reimport_tari_gateway','offline_nonroot_smoke')})
        self.files['runtime-package-rehearsal.json']=json.dumps(self.report).encode()
        self.trusted_report=self.files['runtime-package-rehearsal.json']; self.trusted_manifest=self.files['accepted-evidence-SHA256SUMS']
    def write(self, extra=None):
        manifest={'classification':'INTERNAL_CANDIDATE_NOT_FOR_DISTRIBUTION','app_image_id':self.app,'model_image_id':self.model,'files':{n:{'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)} for n,b in self.files.items()},'release_authorized':False,'redistribution_authorized':False,'independent_evidence_provenance':'NOT_VERIFIED','notice_legal_review':'REQUIRED'}
        with zipfile.ZipFile(self.zip,'w') as z:
            for name,data in self.files.items():z.writestr(name,data)
            z.writestr('candidate-manifest.json',json.dumps(manifest))
            if extra:z.writestr(extra,b'extra')
    def test_exact_transport(self):
        self.write(); r=verify_transport(self.zip,self.trusted_report,self.trusted_manifest)
        self.assertEqual(r['archive_bytes_verified'],'PASS');self.assertFalse(r['release_authorized'])
    def test_self_consistent_repacked_model_rejected(self):
        self.files['tari-image.tar.gz']=b'other-model'; self.write()
        with self.assertRaisesRegex(ValueError,'Archive differs'):verify_transport(self.zip,self.trusted_report,self.trusted_manifest)
    def test_rewritten_rehearsal_report_rejected(self):
        self.files['runtime-package-rehearsal.json']=b'{}';self.write()
        with self.assertRaisesRegex(ValueError,'Trusted report differs'):verify_transport(self.zip,self.trusted_report,self.trusted_manifest)
    def test_unexpected_member_rejected(self):
        self.write('extra.txt')
        with self.assertRaisesRegex(ValueError,'Unexpected ZIP members'):verify_transport(self.zip,self.trusted_report,self.trusted_manifest)
    def test_manifest_substitution_rejected(self):
        self.files['accepted-evidence-SHA256SUMS']=b'other-manifest'; self.write()
        with self.assertRaisesRegex(ValueError,'Trusted manifest differs'):verify_transport(self.zip,self.trusted_report,self.trusted_manifest)

    def test_matching_but_incomplete_rehearsal_rejected(self):
        baseline=dict(self.report)
        for field,value in (('same_daemon_reimport','NOT_RUN'),('original_image_registration_absent_before_load',False),('reimport_tari_gateway','NOT_RUN'),('reimport_banking','FAIL'),('reimport_financial_requests',399),('reimport_financial_requests',True)):
            with self.subTest(field=field,value=value):
                self.report={**baseline,field:value}
                self.files['runtime-package-rehearsal.json']=json.dumps(self.report).encode()
                self.write()
                with self.assertRaisesRegex(ValueError,'Trusted (archive rehearsal|runtime qualification) incomplete'):
                    verify_transport(self.zip,self.files['runtime-package-rehearsal.json'],self.trusted_manifest)
