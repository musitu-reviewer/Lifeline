"""Verify immutable imported source, never relabel a new commit as historical."""
import argparse
import ast
import hashlib
import json
import pathlib
import subprocess

BASELINE = 'cf9e48b7747b942ba484e49430a1885cd28178cf'
MANIFEST_SHA256 = 'c111ef4f1c963e8cd607c0d2f8968ca676377d981cddde51b96cb2f2892d8a9c'
INITIAL_README_BLOB = 'ed250de43da3925663d1fe8dfba99872372b46a7'
ROOT = pathlib.Path(__file__).resolve().parents[1]
def original(baseline, path):
    return subprocess.check_output(['git', 'show', f'{baseline}:{path}'], cwd=ROOT)
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', default=BASELINE, help='Exact immutable commit for separate recovery verification')
    baseline = parser.parse_args().baseline
    if len(baseline) != 40 or any(c not in '0123456789abcdef' for c in baseline):
        raise ValueError('Exact Git commit SHA required')
    raw_manifest = original(baseline, 'TRANSFER_MANIFEST.json')
    assert hashlib.sha256(raw_manifest).hexdigest() == MANIFEST_SHA256, 'Transfer manifest hash mismatch'
    manifest = json.loads(raw_manifest)
    assert len(manifest['files']) == 68, 'Unexpected source-transfer file count'
    for path, digest in manifest['files'].items():
        assert hashlib.sha256(original(baseline, path)).hexdigest() == digest, path
    paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', baseline], cwd=ROOT, text=True).splitlines()
    expected = set(manifest['files']) | {'TRANSFER_MANIFEST.json'}
    if 'README.md' in paths:
        readme = subprocess.check_output(['git', 'rev-parse', f'{baseline}:README.md'], cwd=ROOT, text=True).strip()
        assert readme == INITIAL_README_BLOB, 'Initial GitLab README mismatch'
        expected.add('README.md')
    assert set(paths) == expected, 'Unexpected baseline source inventory'
    source = sorted((ROOT/'lifeline_hospitality').rglob('*.py')) + sorted((ROOT/'tests').rglob('*.py')) + sorted((ROOT/'ci').rglob('*.py'))
    for path in source:
        ast.parse(path.read_text(encoding='utf-8'), filename=str(path.relative_to(ROOT)))
    for path in (ROOT/'lifeline_hospitality').rglob('*.json'):
        json.loads(path.read_text(encoding='utf-8'))
    report = {'classification':'RECOVERED_SOURCE_INTEGRITY_AND_STATIC_PARSE_ONLY','source_files_verified':68,'baseline_commit':baseline,'python_files_parsed':len(source),'release_authorized':False,'native_acceptance':'NOT_RUN'}
    out=ROOT/'foundation-evidence';out.mkdir(exist_ok=True)
    (out/'source-integrity.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
if __name__=='__main__':main()
