"""Bind scoped CI evidence files to one GitLab revision and job; not a release attestation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

MANIFEST_DIR = 'qualification-manifests'
ROOTS = {'foundation-evidence', 'native-evidence', 'pdf-evidence', 'client-evidence', 'concurrent-evidence'}


def identity():
    fields = {'project_id':'CI_PROJECT_ID', 'pipeline_id':'CI_PIPELINE_ID',
              'job_id':'CI_JOB_ID', 'job_name':'CI_JOB_NAME', 'commit_sha':'CI_COMMIT_SHA'}
    result = {key:os.environ.get(var, '') for key, var in fields.items()}
    if result['project_id'] != '90373863':
        raise ValueError('Unexpected project')
    if any(not re.fullmatch(r'[1-9][0-9]*', result[key]) for key in ('pipeline_id', 'job_id')):
        raise ValueError('Exact pipeline and job identity required')
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,128}', result['job_name']):
        raise ValueError('Exact job name required')
    if not re.fullmatch(r'[a-f0-9]{40}', result['commit_sha']):
        raise ValueError('Exact commit SHA required')
    return result


def file_records(root):
    if root.name not in ROOTS or root.is_symlink() or not root.is_dir():
        raise ValueError('Expected an explicit qualification evidence directory')
    files = []
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('Symbolic links are not evidence files')
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError('Nonregular evidence file')
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        files.append({'path':path.relative_to(root).as_posix(), 'sha256':digest,
                      'size_bytes':path.stat().st_size})
    if not files:
        raise ValueError('Empty evidence inventory')
    return files


def inventory(root):
    return {'classification':'SCOPED_JOB_EVIDENCE_INVENTORY', **identity(),
            'evidence_directory':root.name, 'files':file_records(root), 'release_authorized':False,
            'remote_archive_readback':'NOT_ATTESTED'}


EXPECTED_JOBS = {
    "source_integrity": "foundation-evidence",
    "ubuntu_p0_dual_scan": "foundation-evidence",
    "native_image_provenance": "foundation-evidence",
    "native_erpnext_baseline": "native-evidence",
    "financial_pdf_extraction_regression": "pdf-evidence",
    "client_pending_request_regression": "client-evidence",
    "native_concurrent_payment": "concurrent-evidence",
    "unit_build02": "foundation-evidence",
    "unit_build03": "foundation-evidence",
    "unit_financial_evidence": "foundation-evidence",
    "unit_financial_pdf": "foundation-evidence",
    "unit_native_fixture_guard": "foundation-evidence",
    "unit_native_image_lock": "foundation-evidence",
    "unit_p0_branch_scope": "foundation-evidence",
    "unit_p0_scan": "foundation-evidence",
    "unit_policy": "foundation-evidence",
    "unit_qualification_manifest": "foundation-evidence",
    "unit_scoped_candidate": "foundation-evidence",
    "unit_source_recovery": "foundation-evidence",
    "unit_native_transaction_retry": "foundation-evidence"
}


def verify_merged(root, expected_jobs, expected_identity):
    manifest_dir = root / MANIFEST_DIR
    if manifest_dir.is_symlink() or not manifest_dir.is_dir():
        raise ValueError('Missing or unsafe manifest directory')
    if {p.name for p in manifest_dir.iterdir()} != {name+'.json' for name in expected_jobs}:
        raise ValueError('Manifest set does not match required jobs')
    if set(expected_identity) != {'project_id','pipeline_id','commit_sha'}:
        raise ValueError('Exact aggregate identity required')
    claimed = {}
    job_ids = set()
    for name, evidence_dir in sorted(expected_jobs.items()):
        path = manifest_dir / (name+'.json')
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unsafe job manifest')
        data = json.loads(path.read_text(encoding='utf-8'))
        if (data.get('classification') != 'SCOPED_JOB_EVIDENCE_INVENTORY'
                or data.get('release_authorized') is not False
                or data.get('remote_archive_readback') != 'NOT_ATTESTED'
                or data.get('job_name') != name or data.get('evidence_directory') != evidence_dir
                or any(data.get(k) != v for k, v in expected_identity.items())):
            raise ValueError('Incorrect job manifest scope or identity: '+name)
        job_id = data.get('job_id','')
        if not isinstance(job_id,str) or not re.fullmatch(r'[1-9][0-9]*',job_id) or job_id in job_ids:
            raise ValueError('Invalid or duplicate job ID')
        job_ids.add(job_id)
        records = data.get('files')
        if not isinstance(records,list) or not records:
            raise ValueError('Empty job manifest')
        bucket = claimed.setdefault(evidence_dir,{})
        for record in records:
            if not isinstance(record,dict) or not isinstance(record.get('path'),str):
                raise ValueError('Malformed evidence record')
            key = record['path']
            if key in bucket:
                raise ValueError('Multiple jobs claim the same evidence file')
            bucket[key] = record
    for evidence_dir, records in claimed.items():
        actual = {record['path']:record for record in file_records(root/evidence_dir)}
        if records != actual:
            raise ValueError('Merged evidence inventory differs: '+evidence_dir)
    return len(job_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('create','verify','verify-merged'))
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    if args.mode == 'verify-merged':
        current = identity()
        expected_id = {k:current[k] for k in ('project_id','pipeline_id','commit_sha')}
        print('Verified merged job manifests:', verify_merged(args.root, EXPECTED_JOBS, expected_id))
        return
    expected = inventory(args.root)
    manifest_dir = args.root.parent / MANIFEST_DIR
    if manifest_dir.is_symlink():
        raise ValueError('Unsafe manifest directory')
    manifest = manifest_dir / (expected['job_name'] + '.json')
    if manifest.is_symlink():
        raise ValueError('Unsafe manifest file')
    if args.mode == 'create':
        manifest_dir.mkdir(exist_ok=True)
        with manifest.open('x', encoding='utf-8') as stream:
            json.dump(expected, stream, indent=2, sort_keys=True)
            stream.write('\n')
    if json.loads(manifest.read_text(encoding='utf-8')) != expected:
        raise ValueError('Evidence inventory or CI identity mismatch')
    print('Verified evidence files:', len(expected['files']), 'for job', expected['job_id'])


if __name__ == '__main__':
    main()
