"""Synchronize rebuilt public banking assets and the installed ERPNext route.

The publisher wheel is built before Vite. Repack only its generated banking
payload against the recorded builder output, then install offline before any
final image is constructed or scanned. No runtime file modifications.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from banking_asset_preflight import entry_assets

ROOT=Path('/work')
PREFIX='erpnext/public/banking/'
ROUTE='erpnext/www/banking.html'

def require(ok,msg):
    if not ok: raise ValueError(msg)

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def files(root):
    root=Path(root)
    require(root.is_dir() and not root.is_symlink(),'Invalid generated banking directory')
    result={}; total=0
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink(),'Generated banking symlink refused')
        if p.is_dir(): continue
        require(p.is_file() and 0<p.stat().st_size<=64*1024*1024,'Invalid generated banking file')
        total+=p.stat().st_size
        require(total<=512*1024*1024,'Generated banking payload exceeds size bound')
        result[p.relative_to(root).as_posix()]=sha(p)
        require(len(result)<=1024,'Generated banking inventory exceeds bound')
    require(result,'Empty banking payload')
    return result

def synchronize(installed,source,expected):
    installed,source=map(Path,(installed,source))
    public=source/'public/banking'
    route=source/'www/banking.html'
    require(route.is_file() and not route.is_symlink() and sha(route)==expected==sha(public/'index.html'),'Rebuilt route and public entry differ')
    entry_assets(public)
    fresh=files(public)
    old_route=installed/'www/banking.html'
    old_public=installed/'public/banking'
    require(old_route.is_file() and not old_route.is_symlink(),'Original packaged banking route absent')
    old_sha=sha(old_route)
    old_files=files(old_public) if old_public.exists() else {}
    require(not old_public.is_symlink(),'Unexpected packaged banking link')
    if old_public.exists(): shutil.rmtree(old_public)
    shutil.copytree(public,old_public)
    shutil.copyfile(route,old_route)
    require(sha(old_route)==expected and files(old_public)==fresh,'Packaged route or public bytes differ')
    return {'entry_sha256':expected,'prior_entry_sha256':old_sha,
            'prior_public_files':len(old_files),'public_files':len(fresh),
            'route_changed':old_sha!=expected,'generated_assets':fresh}

def payload(path):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        require(len(names)==len(set(names)),'Duplicate wheel member')
        result={}
        for n in names:
            if n.endswith('/') or n.endswith('.dist-info/RECORD'): continue
            require(not n.endswith(('.dist-info/RECORD.jws','.dist-info/RECORD.p7s')),'Signed wheel cannot be silently repacked')
            with z.open(n) as stream: result[n]=hashlib.file_digest(stream,'sha256').hexdigest()
        return result

def command(*args):
    env={**os.environ,'PIP_NO_INDEX':'1','PYTHONNOUSERSITE':'1','PIP_DISABLE_PIP_VERSION_CHECK':'1'}
    subprocess.run([str(x) for x in args],cwd=ROOT,env=env,check=True,timeout=900)

def inventory(py):
    return json.loads(subprocess.check_output([str(py),'-c',"import importlib.metadata as m,json;print(json.dumps(sorted((d.metadata['Name'].lower(),d.version) for d in m.distributions())))"],text=True))

def verify_runtime():
    import importlib.util
    installed=Path(importlib.util.find_spec('erpnext').origin).parent
    require(os.getuid()!=0 and installed.is_relative_to(ROOT/'qualified-venv'),'Exact installed package required')
    source=ROOT/'bench/apps/erpnext/erpnext'
    rebuilt=source/'public/banking'
    expected=sha(rebuilt/'index.html')
    require(sha(source/'www/banking.html')==sha(installed/'www/banking.html')==expected,'Route differs from built entry')
    require(files(installed/'public/banking')==files(rebuilt),'Installed banking asset bytes differ')
    entry_assets(rebuilt)
    print(json.dumps({'classification':'EXACT_COMBINED_BANKING_PAYLOAD_READBACK_NOT_RELEASE','entry_sha256':expected,'route_template':'PASS','public_asset_bytes':'PASS','release_authorized':False},sort_keys=True))

def main():
    require(os.getuid()!=0 and os.getgid()!=0 and Path.cwd()==ROOT,'Restricted offline builder required')
    source=ROOT/'bench/apps/erpnext/erpnext'
    report=json.loads((ROOT/'node-bench-evidence/report.json').read_text())
    require(report.get('banking_family')=='PASS_SCOPED' and report.get('release_authorized') is False,'Approved banking build evidence absent')
    expected=report['banking_entry_sha256']
    originals=list((ROOT/'wheel-erpnext').glob('erpnext-16.63.0-*.whl'))
    require(len(originals)==1,'Exact publisher ERPNext wheel absent')
    original=originals[0]
    original_sha=sha(original)
    require(original_sha==json.loads((ROOT/'integration-evidence/built-wheel-hashes.json').read_text())['erpnext'],'Original ERPNext wheel digest differs')
    scratch=ROOT/'banking-repacked';scratch.mkdir()
    unpack=scratch/'unpack';unpack.mkdir()
    command(sys.executable,'-m','wheel','unpack','--dest',unpack,original)
    dirs=list(unpack.iterdir());require(len(dirs)==1 and dirs[0].is_dir(),'Unexpected unpacked wheel root')
    result=synchronize(dirs[0]/'erpnext',source,expected)
    dest=scratch/'wheel';dest.mkdir()
    command(sys.executable,'-m','wheel','pack','--dest-dir',dest,dirs[0])
    wheel=dest/original.name
    require(wheel.is_file() and len(list(dest.glob('*.whl')))==1,'Wheel identity changed')
    before=payload(original);after=payload(wheel)
    want={n:h for n,h in before.items() if n!=ROUTE and not n.startswith(PREFIX)}
    want[ROUTE]=expected
    want.update({PREFIX+n:h for n,h in result['generated_assets'].items()})
    require(after==want,'Unrelated wheel payload or banking bytes differ')
    digest=sha(wheel);py=ROOT/'qualified-venv/bin/python';prior=inventory(py)
    requirements=scratch/'requirements.txt';requirements.write_text(wheel.as_uri()+' --hash=sha256:'+digest+'\n')
    command(py,'-m','pip','--isolated','install','--no-index','--no-deps','--force-reinstall','--require-hashes','-r',requirements)
    require(inventory(py)==prior,'Unexpected installed distribution drift')
    command(py,'-m','pip','check')
    command(py,'-c',"""import hashlib,importlib.util,json,pathlib,sys
root=pathlib.Path(importlib.util.find_spec('erpnext').origin).parent
assert root.is_relative_to(pathlib.Path('/work/qualified-venv'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert sha(root/'www/banking.html')==sys.argv[1]
public=root/'public/banking'
assert {p.relative_to(public).as_posix():sha(p) for p in public.rglob('*') if p.is_file()}==json.loads(sys.argv[2])
""",expected,json.dumps(result['generated_assets'],sort_keys=True))
    result.update(classification='SCOPED_PREIMAGE_BANKING_WHEEL_RECONCILIATION_NOT_RELEASE',
                  original_wheel_sha256=original_sha,derived_wheel_sha256=digest,
                  unrelated_payload_unchanged=True,other_distributions_unchanged=True,
                  installed_readback='PASS',whole_image_scan='NOT_RUN',native_browser='NOT_RUN',release_authorized=False)
    (ROOT/'banking-wheel-reconciliation.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='generated_assets'},sort_keys=True))

if __name__=='__main__':
    if sys.argv[1:]==['verify-runtime']: verify_runtime()
    elif not sys.argv[1:]: main()
    else: raise SystemExit('Unexpected banking reconciliation stage')
