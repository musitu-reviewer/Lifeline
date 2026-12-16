"""Bind scoped CI evidence files to one GitLab revision and job; not a release attestation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

MANIFEST_DIR = 'qualification-manifests'
ROOTS = {'foundation-evidence', 'native-evidence', 'pdf-evidence', 'client-evidence'}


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


def inventory(root):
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
    return {'classification':'SCOPED_JOB_EVIDENCE_INVENTORY', **identity(),
            'evidence_directory':root.name, 'files':files, 'release_authorized':False,
            'remote_archive_readback':'NOT_ATTESTED'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('create','verify'))
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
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
