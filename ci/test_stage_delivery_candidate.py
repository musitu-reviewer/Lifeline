import hashlib
import json
import pathlib
import tempfile
import unittest
import subprocess
import sys
import zipfile
from test_verify_delivery_image_archive import make_archive

SCRIPT = pathlib.Path(__file__).with_name('stage_delivery_candidate.py')


class DeliveryTest(unittest.TestCase):
    def test_candidate_and_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            src = p / 'inputs'
            src.mkdir()
            app = src / 'runtime-image.tar.gz'
            model = src / 'tari-image.tar.gz'
            notices = src / 'NOTICE.txt'
            evidence = src / 'accepted-evidence-SHA256SUMS'
            app_id = make_archive(app, label='app')
            model_id = make_archive(model, label='model')
            for path, data in [(notices, b'Unreviewed fixture notices'), (evidence, b'evidence manifest fixture')]:
                path.write_bytes(data)
            def sha(path):
                return hashlib.sha256(path.read_bytes()).hexdigest()
            report = {'classification': 'SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE',
                      'release_authorized': False, 'image_id': app_id,
                      'model_image_id': model_id, 'archive_sha256': sha(app),
                      'archive_bytes': app.stat().st_size, 'model_archive_sha256': sha(model),
                      'model_archive_bytes': model.stat().st_size,
                      'accepted_evidence_manifest_sha256': sha(evidence), 'archive_integrity': 'PASS',
                      'same_daemon_reimport': 'PASS', 'original_image_registration_absent_before_load': True,
                      'distribution_rights': 'REVIEW_REQUIRED', 'reimport_financial_requests':400,
                      'reimport_flow_local_sessions':'PASS_SCOPED_EXACT_PAIR',
                      'reimport_native_flow_site':'PASS_SCOPED_EXACT_PAIR',
                      'reimport_tari_speech':'PASS_SCOPED_EXACT_PAIR',
                      'raw_application_severity':{n:{'critical':0,'high':0} for n in ('trivy','grype')},
                      'phase1_residual_risk':{'classification':'SCOPED_PHASE1_RESIDUAL_RISK_NOT_RELEASE','image_id':app_id,
                          'accepted':True,'release_authorized':False,'owner_checkpoint':'0beb60764395b771c114939cc5fd9d8561a0729a9750c9c48d4e68f86a1bc1db',
                          'records':{'trivy':[],'grype':[]},'reason':'ZERO_SEVERE'},
                      **{k:'PASS' for k in ('model_payload_readback','model_offline_inference','fresh_synthetic_native_installation','reimport_database_restore','reimport_attachment_restore','reimport_financial_print','reimport_banking','reimport_scheduler_lifecycle','reimport_browser','reimport_flow_daemon','reimport_tari_gateway','offline_nonroot_smoke')}}
            (src / 'runtime-package-rehearsal.json').write_text(json.dumps(report))
            cmd = [sys.executable, str(SCRIPT), str(src), str(p / 'candidate.zip')]
            r = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            with zipfile.ZipFile(p / 'candidate.zip') as z:
                self.assertEqual(set(z.namelist()), {'runtime-image.tar.gz', 'tari-image.tar.gz', 'NOTICE.txt',
                                                   'accepted-evidence-SHA256SUMS', 'runtime-package-rehearsal.json', 'candidate-manifest.json'})
                m = json.loads(z.read('candidate-manifest.json'))
                self.assertFalse(m['release_authorized'])
                self.assertFalse(m['redistribution_authorized'])
            # A final metadata manifest cannot substitute for the accepted pre-rehearsal manifest.
            (src/'SHA256SUMS').write_bytes(b'final metadata manifest')
            evidence.rename(src/'saved-manifest')
            r = subprocess.run([*cmd[:-1], str(p/'missing.zip')], capture_output=True,text=True)
            self.assertNotEqual(r.returncode,0)
            (src/'saved-manifest').rename(evidence)
            for field in ('reimport_attachment_restore','reimport_financial_print','reimport_browser','reimport_flow_daemon','reimport_tari_gateway'):
                bad={**report,field:'NOT_RUN'}
                (src/'runtime-package-rehearsal.json').write_text(json.dumps(bad))
                r=subprocess.run([*cmd[:-1],str(p/'incomplete.zip')],capture_output=True,text=True)
                self.assertNotEqual(r.returncode,0)
                self.assertFalse((p/'incomplete.zip').exists())
            (src/'runtime-package-rehearsal.json').write_text(json.dumps(report))
            app.write_bytes(b'tampered')
            r = subprocess.run([*cmd[:-1], str(p / 'bad.zip')], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse((p / 'bad.zip').exists())


if __name__ == '__main__':
    unittest.main()
