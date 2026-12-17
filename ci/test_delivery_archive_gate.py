import hashlib
import json
import pathlib
import tempfile
import unittest
from stage_delivery_candidate import stage
from test_verify_delivery_image_archive import make_archive


class DeliveryArchiveGate(unittest.TestCase):
    def inputs(self, root, bogus=False):
        app, model = root/'runtime-image.tar.gz', root/'tari-image.tar.gz'
        app_id = make_archive(app, label='app')
        model_id = make_archive(model, label='model')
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
