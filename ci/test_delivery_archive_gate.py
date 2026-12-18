import hashlib
import json
import pathlib
import tempfile
import unittest
from stage_delivery_candidate import stage
from test_verify_delivery_image_archive import make_archive


class DeliveryArchiveGate(unittest.TestCase):
    def inputs(self, root, bogus=False, app_tag="lifeline-test:qualification", model_tag="lifeline-test:qualification"):
        app, model = root/'runtime-image.tar.gz', root/'tari-image.tar.gz'
        app_id = make_archive(app, label='app', tag=app_tag)
        model_id = make_archive(model, label='model', tag=model_tag)
        if bogus:
            app.write_bytes(b'not a Docker archive, but its outer hash is correct')
        (root/'NOTICE.txt').write_text('Unreviewed synthetic notice only')
        evidence=root/'accepted-evidence-SHA256SUMS'
        evidence.write_text('synthetic fixture only')
        def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
        report={'classification':'SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE',
                'release_authorized':False,'distribution_rights':'REVIEW_REQUIRED',
                'archive_integrity':'PASS','same_daemon_reimport':'PASS',
                'original_image_registration_absent_before_load':True,
                'image_id':app_id,'model_image_id':model_id,
                'archive_sha256':sha(app),'archive_bytes':app.stat().st_size,
                'model_archive_sha256':sha(model),'model_archive_bytes':model.stat().st_size,
                'accepted_evidence_manifest_sha256':sha(evidence),
                'reimport_financial_requests':400,
                'reimport_flow_local_sessions':'PASS_SCOPED_EXACT_PAIR',
                'reimport_native_flow_site':'PASS_SCOPED_EXACT_PAIR',
                'reimport_tari_speech':'PASS_SCOPED_EXACT_PAIR',
                'raw_application_severity':{n:{'critical':0,'high':0} for n in ('trivy','grype')},
                'phase1_residual_risk':{'classification':'SCOPED_PHASE1_RESIDUAL_RISK_NOT_RELEASE','image_id':app_id,
                    'accepted':True,'release_authorized':False,'owner_checkpoint':'0beb60764395b771c114939cc5fd9d8561a0729a9750c9c48d4e68f86a1bc1db',
                    'records':{'trivy':[],'grype':[]},'reason':'ZERO_SEVERE'},
                **{k:'PASS' for k in ('model_payload_readback','model_offline_inference','fresh_synthetic_native_installation','reimport_database_restore','reimport_attachment_restore','reimport_financial_print','reimport_banking','reimport_scheduler_lifecycle','reimport_browser','reimport_flow_daemon','reimport_tari_gateway','offline_nonroot_smoke')}}
        (root/'runtime-package-rehearsal.json').write_text(json.dumps(report))
    def test_valid_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); self.inputs(p)
            m=stage(p,p/'candidate.zip')
            self.assertFalse(m['release_authorized'])
            self.assertTrue((p/'candidate.zip').is_file())
    def test_self_consistent_bogus_archive_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); self.inputs(p,bogus=True)
            with self.assertRaises(ValueError): stage(p,p/'candidate.zip')
            self.assertFalse((p/'candidate.zip').exists())

    def test_missing_or_mismatched_revised_receipt_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); self.inputs(p)
            receipt=p/'runtime-package-rehearsal.json'
            base=json.loads(receipt.read_text())
            for case in ('missing_flow','missing_risk','wrong_image','rejected_risk','count_mismatch','critical'):
                with self.subTest(case=case):
                    report=json.loads(json.dumps(base))
                    if case=='missing_flow': del report['reimport_flow_local_sessions']
                    elif case=='missing_risk': del report['phase1_residual_risk']
                    elif case=='wrong_image': report['phase1_residual_risk']['image_id']=report['model_image_id']
                    elif case=='rejected_risk': report['phase1_residual_risk']['accepted']=False
                    elif case=='count_mismatch': report['raw_application_severity']['trivy']['high']=1
                    else: report['raw_application_severity']['grype']['critical']=1
                    receipt.write_text(json.dumps(report))
                    output=p/(case+'.zip')
                    with self.assertRaises(ValueError): stage(p,output)
                    self.assertFalse(output.exists())

    def test_named_residuals_can_stage_but_unrelated_high_cannot(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); self.inputs(p)
            receipt=p/'runtime-package-rehearsal.json'
            report=json.loads(receipt.read_text())
            rows=[{'package':n,'version':'1:4.17.4-2ubuntu3.2','id':'CVE-2026-150246','severity':'HIGH','ubuntu_deb':True} for n in ('passwd','login.defs')]
            report['phase1_residual_risk']['records']={n:rows for n in ('trivy','grype')}
            report['phase1_residual_risk']['reason']='OWNER_ACCEPTED_NAMED_RESIDUALS'
            report['raw_application_severity']={n:{'critical':0,'high':2} for n in ('trivy','grype')}
            receipt.write_text(json.dumps(report))
            self.assertFalse(stage(p,p/'candidate.zip')['release_authorized'])
            report['phase1_residual_risk']['records']['trivy'][0]['package']='unapproved'
            receipt.write_text(json.dumps(report))
            with self.assertRaises(ValueError): stage(p,p/'bad.zip')
            self.assertFalse((p/'bad.zip').exists())

    def test_observed_metadata_difference_requires_explicit_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); self.inputs(p)
            receipt=p/'runtime-package-rehearsal.json'
            report=json.loads(receipt.read_text())
            rows=[{'package':n,'version':'1:4.17.4-2ubuntu3.2','id':'CVE-2026-150246','severity':'HIGH','ubuntu_deb':True} for n in ('passwd','login.defs')]
            report['phase1_residual_risk'].update(records={'trivy':[],'grype':rows},reason='OWNER_ACCEPTED_NAMED_RESIDUALS')
            report['raw_application_severity']['grype']['high']=2
            receipt.write_text(json.dumps(report))
            with self.assertRaises(ValueError): stage(p,p/'unlabeled.zip')
            self.assertFalse((p/'unlabeled.zip').exists())
            report['phase1_residual_risk']['scanner_disposition']='TRIVY_ZERO_GRYPE_NAMED_PAIR'
            receipt.write_text(json.dumps(report))
            self.assertFalse(stage(p,p/'observed.zip')['release_authorized'])
            report['phase1_residual_risk']['records']['grype'].pop()
            report['raw_application_severity']['grype']['high']=1
            receipt.write_text(json.dumps(report))
            with self.assertRaises(ValueError): stage(p,p/'partial.zip')
            self.assertFalse((p/'partial.zip').exists())

    def test_restored_native_flow_and_tari_speech_are_mandatory(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); self.inputs(p)
            receipt=p/'runtime-package-rehearsal.json'
            base=json.loads(receipt.read_text())
            for key in ('reimport_native_flow_site','reimport_tari_speech'):
                for value in (None,'NOT_RUN','PASS_SCOPED'):
                    with self.subTest(key=key,value=value):
                        report=dict(base)
                        if value is None: del report[key]
                        else: report[key]=value
                        receipt.write_text(json.dumps(report))
                        output=p/(key+str(value)+'.zip')
                        with self.assertRaises(ValueError): stage(p,output)
                        self.assertFalse(output.exists())
