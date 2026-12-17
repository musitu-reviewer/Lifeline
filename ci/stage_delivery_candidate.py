"""Stage an INTERNAL ONLY candidate from retained rehearsal artifacts.
Does not authorize distribution or validate independent evidence provenance.
Run only on a controlled host with synthetic data; never upload this output.
"""
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import zipfile
from verify_delivery_image_archive import verify_stream

NAMES = ('runtime-image.tar.gz', 'tari-image.tar.gz', 'NOTICE.txt',
         'accepted-evidence-SHA256SUMS', 'runtime-package-rehearsal.json')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stage(root, output):
    root, output = pathlib.Path(root), pathlib.Path(output)
    require(root.is_dir() and not root.is_symlink(), 'Invalid input directory')
    require(not output.exists() and not output.is_symlink(), 'Output already exists')
    require(output.parent.is_dir(), 'Missing output directory')
    for name in NAMES:
        p = root / name
        require(p.is_file() and not p.is_symlink(), f'Missing or invalid input: {name}')
    report_bytes = (root / NAMES[4]).read_bytes()
    report = json.loads(report_bytes)
    require(report.get('classification') == 'SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE' and
            report.get('release_authorized') is False and
            report.get('distribution_rights') == 'REVIEW_REQUIRED', 'Unexpected rehearsal scope')
    require(report.get('archive_integrity') == report.get('same_daemon_reimport') == 'PASS' and
            report.get('original_image_registration_absent_before_load') is True, 'Archive rehearsal incomplete')
    require(all(report.get(k) == 'PASS' for k in ('model_payload_readback','model_offline_inference','fresh_synthetic_native_installation','reimport_database_restore','reimport_attachment_restore','reimport_financial_print','reimport_banking','reimport_scheduler_lifecycle','reimport_browser','reimport_flow_daemon','reimport_tari_gateway','offline_nonroot_smoke')) and type(report.get('reimport_financial_requests')) is int and report['reimport_financial_requests']==400, 'Reimport runtime qualification incomplete')
    images = [report.get(k) for k in ('image_id', 'model_image_id')]
    require(all(isinstance(v, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', v) for v in images) and
            images[0] != images[1], 'Invalid image identities')
    # Receipt consistency only: independent raw evidence provenance remains required.
    require(report.get('reimport_flow_local_sessions')=='PASS_SCOPED_EXACT_PAIR',
            'Restored-pair Flow session qualification missing')
    require(report.get('reimport_native_flow_site')=='PASS_SCOPED_EXACT_PAIR',
            'Restored-pair native Flow site qualification missing')
    require(report.get('reimport_tari_speech')=='PASS_SCOPED_EXACT_PAIR',
            'Restored-pair Tari speech qualification missing')
    risk=report.get('phase1_residual_risk')
    counts=report.get('raw_application_severity')
    require(isinstance(risk,dict) and risk.get('classification')=='SCOPED_PHASE1_RESIDUAL_RISK_NOT_RELEASE'
            and risk.get('image_id')==images[0] and risk.get('accepted') is True
            and risk.get('release_authorized') is False
            and risk.get('owner_checkpoint')=='0beb60764395b771c114939cc5fd9d8561a0729a9750c9c48d4e68f86a1bc1db',
            'Current exact-image Phase 1 risk disposition missing')
    records=risk.get('records')
    require(isinstance(records,dict) and isinstance(counts,dict)
            and set(records)==set(counts)=={'trivy','grype'}, 'Incomplete scanner receipt')
    packages={}
    for scanner in ('trivy','grype'):
        rows,c=records[scanner],counts[scanner]
        require(isinstance(rows,list) and isinstance(c,dict)
                and type(c.get('critical')) is int and c['critical']==0
                and type(c.get('high')) is int and c['high']==len(rows)<=2,
                'Raw severity receipt differs')
        require(all(isinstance(r,dict) and r.get('package') in ('passwd','login.defs')
                    and r.get('version')=='1:4.17.4-2ubuntu3.2'
                    and r.get('id')=='CVE-2026-150246' and r.get('severity')=='HIGH'
                    and r.get('ubuntu_deb') is True for r in rows),
                'Unapproved residual finding in receipt')
        packages[scanner]={r['package'] for r in rows}
        require(len(packages[scanner])==len(rows),'Duplicate residual finding in receipt')
    observed_difference=not packages['trivy'] and packages['grype']=={'passwd','login.defs'}
    require((packages['trivy']==packages['grype'] and 'scanner_disposition' not in risk
             or observed_difference and risk.get('scanner_disposition')=='TRIVY_ZERO_GRYPE_NAMED_PAIR')
            and risk.get('reason')==('OWNER_ACCEPTED_NAMED_RESIDUALS' if any(packages.values()) else 'ZERO_SEVERE'),
            'Inconsistent risk disposition')
    expected = {NAMES[0]: (report['archive_sha256'], report['archive_bytes']),
                NAMES[1]: (report['model_archive_sha256'], report['model_archive_bytes']),
                NAMES[3]: (report['accepted_evidence_manifest_sha256'], None),
                NAMES[4]: (hashlib.sha256(report_bytes).hexdigest(), len(report_bytes))}
    require(all(isinstance(h, str) and re.fullmatch(r'[0-9a-f]{64}', h) and
                (n is None or (type(n) is int and n > 0)) for h, n in expected.values()), 'Invalid rehearsal hashes or sizes')
    fd, tmp = tempfile.mkstemp(prefix='.internal-candidate-', dir=output.parent)
    os.close(fd)
    try:
        records = {}
        with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as z:
            for name in NAMES:
                h, size = hashlib.sha256(), 0
                with (root / name).open('rb') as inp, z.open(name, 'w', force_zip64=True) as dest:
                    while chunk := inp.read(1024 * 1024):
                        dest.write(chunk); h.update(chunk); size += len(chunk)
                digest = h.hexdigest()
                require(size > 0, f'Empty input: {name}')
                if name in expected:
                    wanted, wanted_size = expected[name]
                    require(digest == wanted and (wanted_size is None or wanted_size == size), f'Input differs from rehearsal: {name}')
                records[name] = {'sha256': digest, 'bytes': size}
            manifest = {'classification': 'INTERNAL_CANDIDATE_NOT_FOR_DISTRIBUTION',
                        'app_image_id': images[0], 'model_image_id': images[1],
                        'files': records, 'release_authorized': False, 'redistribution_authorized': False,
                        'independent_evidence_provenance': 'NOT_VERIFIED', 'notice_legal_review': 'REQUIRED'}
            z.writestr('candidate-manifest.json', json.dumps(manifest, sort_keys=True, indent=2))
        with zipfile.ZipFile(tmp) as z:
            require(z.testzip() is None, 'ZIP readback failed')
            for name, image in zip(NAMES[:2], images, strict=True):
                with z.open(name) as member:
                    verify_stream(member, image)
        os.link(tmp, output)
        return manifest
    finally:
        os.unlink(tmp)


if __name__ == '__main__':
    try:
        if len(sys.argv) != 3:
            raise ValueError('Usage: stage_delivery_candidate.py INPUT_DIR OUTPUT_ZIP')
        print(json.dumps(stage(sys.argv[1], sys.argv[2]), sort_keys=True))
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        print(f'Candidate staging refused: {exc}', file=sys.stderr)
        raise SystemExit(1)
