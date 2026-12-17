"""Synchronize the native ERPNext route to the rebuilt Vite output before scanning."""
import base64,csv,hashlib,io,json,os,pathlib,subprocess,sys,zipfile

ROUTE='erpnext/www/banking.html'
RECORD='erpnext-16.63.0.dist-info/RECORD'
def require(ok,message):
    if not ok: raise ValueError(message)
def digest(data): return hashlib.sha256(data).hexdigest()
def record_hash(data): return 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
def repack(original,target,fresh):
    require(original.is_file() and not original.is_symlink() and not target.exists(),'Expected original and fresh destination')
    require(original.name==target.name and original.name.startswith('erpnext-16.63.0-'),'Unexpected wheel identity')
    require(isinstance(fresh,bytes) and 0<len(fresh)<=1024*1024,'Invalid rebuilt HTML')
    with zipfile.ZipFile(original) as src:
        names=src.namelist()
        require(len(names)==len(set(names)) and ROUTE in names and RECORD in names and not any(n in names for n in (RECORD+'.jws',RECORD+'.p7s')),'Unexpected wheel members')
        old=src.read(ROUTE)
        rows=list(csv.reader(io.StringIO(src.read(RECORD).decode(),newline='')))
        require(all(len(r)==3 for r in rows) and len({r[0] for r in rows})==len(rows),'Invalid wheel RECORD')
        entry=next((r for r in rows if r[0]==ROUTE),None)
        require(entry==[ROUTE,record_hash(old),str(len(old))],'Original route RECORD mismatch')
        entry[:]=[ROUTE,record_hash(fresh),str(len(fresh))]
        output=io.StringIO(newline='');csv.writer(output,lineterminator='\n').writerows(rows)
        with zipfile.ZipFile(target,'x') as dst:
            for info in src.infolist():
                dst.writestr(info,fresh if info.filename==ROUTE else output.getvalue().encode() if info.filename==RECORD else src.read(info.filename))
        with zipfile.ZipFile(target) as dst:
            require(dst.testzip() is None and dst.namelist()==names,'Derived wheel invalid')
            for n in names:
                if n!=RECORD:require(dst.read(n)==(fresh if n==ROUTE else src.read(n)),'Unrelated payload change')
    return target

def main():
    from banking_asset_preflight import entry_assets
    root=pathlib.Path('/work'); require(pathlib.Path.cwd()==root and os.getuid()!=0 and os.getgid()!=0,'Restricted builder required')
    app=root/'bench/apps/erpnext/erpnext'; public=app/'public/banking'; route=app/'www/banking.html'
    require(all(p.is_file() and not p.is_symlink() for p in (route,public/'index.html')),'Rebuilt banking routes missing')
    fresh=(public/'index.html').read_bytes();require(route.read_bytes()==fresh,'Vite native route copy differs'); assets=entry_assets(public)
    wheels=list((root/'wheel-erpnext').glob('erpnext-16.63.0-*.whl'));require(len(wheels)==1,'Exact original wheel required')
    original=wheels[0];out=root/'banking-derived-wheel';out.mkdir(); target=repack(original,out/original.name,fresh)
    py=root/'qualified-venv/bin/python'; code='import erpnext,pathlib,hashlib; print(hashlib.sha256((pathlib.Path(erpnext.__file__).parent/"www/banking.html").read_bytes()).hexdigest())'
    with zipfile.ZipFile(original) as z:old_hash=digest(z.read(ROUTE))
    require(subprocess.check_output([str(py),'-c',code],text=True).strip()==old_hash,'Installed original route differs')
    inventory='import importlib.metadata as m,json; print(json.dumps(sorted((d.metadata["Name"],d.version) for d in m.distributions())))'
    before=subprocess.check_output([str(py),'-c',inventory]);wheel_sha=digest(target.read_bytes());req=out/'requirements.txt';req.write_text(target.as_uri()+' --hash=sha256:'+wheel_sha+'\n')
    subprocess.run([str(py),'-m','pip','--isolated','install','--no-index','--no-deps','--force-reinstall','--require-hashes','-r',str(req)],check=True,timeout=600)
    subprocess.run([str(py),'-m','pip','check'],check=True,timeout=120)
    require(subprocess.check_output([str(py),'-c',inventory])==before and subprocess.check_output([str(py),'-c',code],text=True).strip()==digest(fresh),'Installed route or distribution identity differs')
    report={'classification':'SCOPED_PRE_SCAN_BANKING_ROUTE_WHEEL_ALIGNMENT','original_wheel_sha256':digest(original.read_bytes()),'derived_wheel_sha256':wheel_sha,'original_route_sha256':old_hash,'rebuilt_route_sha256':digest(fresh),'installed_route_matches_vite':True,'all_other_wheel_payload_unchanged':True,'distribution_inventory_unchanged':True,'emitted_assets':len(assets),'native_browser':'NOT_RUN','release_authorized':False}
    (root/'banking-route-wheel-alignment.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':main()
