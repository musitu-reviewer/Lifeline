"""Reconcile the authenticated ERPNext banking template with the rebuilt Vite payload.

Run only in the disposable offline builder before the runtime image is scanned.
The original publisher wheel remains intact; the derived wheel changes only
generated banking assets, its route template, and regenerated wheel RECORD.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import zipfile
from banking_asset_preflight import entry_assets

def require(ok,message):
    if not ok: raise ValueError(message)

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def inventory(root):
    require(root.is_dir() and not root.is_symlink(),'Banking directory missing or linked')
    rows={}
    total=0
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink(),'Unexpected generated asset symlink')
        if p.is_dir(): continue
        require(p.is_file() and 0<p.stat().st_size<=64*1024*1024,'Invalid generated asset')
        total+=p.stat().st_size
        require(len(rows)<1024 and total<=512*1024*1024,'Generated banking payload exceeds bound')
        rows[p.relative_to(root).as_posix()]=sha(p)
    require('index.html' in rows,'Generated banking index absent')
    return rows

def verify_payload(installed,rebuilt):
    installed,rebuilt=map(pathlib.Path,(installed,rebuilt))
    public=rebuilt/'public/banking'
    template=rebuilt/'www/banking.html'
    require(template.is_file() and not template.is_symlink() and template.read_bytes()==(public/'index.html').read_bytes(),'Rebuilt route differs from Vite entry')
    expected=inventory(public)
    entry_assets(public)
    actual=installed/'public/banking'
    require(inventory(actual)==expected,'Packaged banking assets differ from rebuild')
    target=installed/'www/banking.html'
    require(target.is_file() and not target.is_symlink() and target.read_bytes()==template.read_bytes(),'Packaged banking route differs from rebuild')
    return {'route_template':'PASS','public_asset_bytes':'PASS','template_sha256':sha(template),'public_files':len(expected),'public_manifest_sha256':hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(',',':')).encode()).hexdigest()}

def reconcile(original,rebuilt):
    original,rebuilt=map(pathlib.Path,(original,rebuilt))
    require(original.resolve()!=rebuilt.resolve(),'Distinct wheel and rebuilt package roots required')
    target=original/'public/banking'
    template=original/'www/banking.html'
    source=rebuilt/'public/banking'
    new_template=rebuilt/'www/banking.html'
    require(new_template.is_file() and not new_template.is_symlink() and new_template.read_bytes()==(source/'index.html').read_bytes(),'Rebuilt route differs from Vite entry')
    inventory(source);entry_assets(source)
    inventory(target)
    require(template.is_file() and not template.is_symlink(),'Original generated route absent')
    old_sha=sha(template)
    # Only the disposable unpacked wheel is modified. Preserve all nonbanking
    # source and the original wheel archive; remove obsolete generated files.
    shutil.rmtree(target)
    shutil.copytree(source,target)
    shutil.copyfile(new_template,template)
    report=verify_payload(original,rebuilt)
    report['previous_template_sha256']=old_sha
    return report

def wheel_files(path):
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Invalid wheel archive')
        rows={}
        for info in z.infolist():
            if info.is_dir(): continue
            p=pathlib.PurePosixPath(info.filename)
            require(not p.is_absolute() and '..' not in p.parts,'Unexpected wheel member')
            with z.open(info) as f: rows[info.filename]=hashlib.file_digest(f,'sha256').hexdigest()
        return rows

def permitted(path):
    return path=='erpnext/www/banking.html' or path.startswith('erpnext/public/banking/') or path=='erpnext-16.63.0.dist-info/RECORD'

def main():
    root=pathlib.Path('/work')
    require(os.getuid()!=0 and os.getgid()!=0,'Nonroot offline builder required')
    rebuilt=root/'bench/apps/erpnext/erpnext'
    if sys.argv[1:]==['verify-runtime']:
        import erpnext
        installed=pathlib.Path(erpnext.__file__).parent
        require(installed.is_relative_to(pathlib.Path('/work/qualified-venv')),'Unexpected installed package path')
        report=verify_payload(installed,rebuilt)
        print(json.dumps({'classification':'EXACT_COMBINED_BANKING_PAYLOAD_READBACK_NOT_RELEASE',**report,'release_authorized':False}))
        return
    require(sys.argv[1:]==['integrate'],'Exact stage required')
    originals=list((root/'wheel-erpnext').glob('erpnext-16.63.0-*.whl'))
    require(len(originals)==1,'Exact original ERPNext wheel required')
    old=originals[0]
    expected=json.loads((root/'integration-evidence/built-wheel-hashes.json').read_text())['erpnext']
    require(sha(old)==expected,'Original wheel identity differs')
    work=root/'banking-wheel-reconciliation';work.mkdir()
    unpack=work/'unpack';unpack.mkdir()
    dest=work/'derived';dest.mkdir()
    subprocess.run([sys.executable,'-m','wheel','unpack',str(old),'--dest',str(unpack)],check=True)
    dirs=list(unpack.iterdir());require(len(dirs)==1 and dirs[0].is_dir(),'Unexpected unpacked wheel')
    report=reconcile(dirs[0]/'erpnext',rebuilt)
    subprocess.run([sys.executable,'-m','wheel','pack',str(dirs[0]),'--dest-dir',str(dest)],check=True)
    candidates=list(dest.glob('*.whl'));require(len(candidates)==1 and candidates[0].name==old.name,'Unexpected derived wheel identity')
    new=candidates[0]
    before,after=wheel_files(old),wheel_files(new)
    delta={name for name in before.keys()|after.keys() if before.get(name)!=after.get(name)}
    require(delta and all(permitted(n) for n in delta) and 'erpnext/www/banking.html' in delta,'Unexpected or absent banking wheel delta')
    require('erpnext/www/banking.py' in before and before['erpnext/www/banking.py']==after.get('erpnext/www/banking.py'),'Banking authorization controller changed')
    py=str(root/'qualified-venv/bin/python')
    req=work/'requirements.txt';req.write_text(new.as_uri()+' --hash=sha256:'+sha(new)+'\n')
    subprocess.run([py,'-m','pip','--isolated','install','--no-index','--no-deps','--force-reinstall','--require-hashes','-r',str(req)],check=True)
    subprocess.run([py,'-m','pip','check'],check=True)
    installed=pathlib.Path(subprocess.check_output([py,'-c','import erpnext;print(erpnext.__file__)'],text=True).strip()).parent
    require(installed.is_relative_to(root/'qualified-venv'),'Unexpected installed package location')
    actual=verify_payload(installed,rebuilt)
    require(all(report[k]==v for k,v in actual.items()),'Installed banking readback differs')
    report.update(classification='SCOPED_REBUILT_BANKING_WHEEL_INTEGRATION_NOT_RELEASE',original_wheel_sha256=sha(old),derived_wheel_sha256=sha(new),changed_wheel_members=len(delta),unrelated_wheel_members_unchanged=True,authorization_controller_unchanged=True,release_authorized=False)
    (root/'banking-wheel-integration.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,sort_keys=True))
if __name__=='__main__': main()
