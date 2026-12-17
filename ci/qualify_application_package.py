"""Package the actual rollback-tested wheels without altering their bytes.

This is an application-only synthetic qualification artifact. Never install
against a production site, publish as a release, or claim runtime acceptance.
"""
import base64,csv,hashlib,io,json,os,pathlib,shutil,subprocess,sys,tempfile,zipfile
from collect_release_dossier import inventory,require,digest

FILENAME="lifeline_hospitality-0.1.0-py3-none-any.whl"
SOURCE_RUN=50014036649
SOURCE_ARTIFACT=17097361211
DIST="lifeline_hospitality-0.1.0.dist-info/"

def verify_wheel(path,expected):
    require(path.is_file() and not path.is_symlink() and digest(path)==expected,"Rollback-tested wheel bytes changed")
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        require(len(set(names))==len(names) and z.testzip() is None,"Wheel archive invalid")
        for n in names:
            rel=pathlib.PurePosixPath(n)
            require(not rel.is_absolute() and ".." not in rel.parts and "\\" not in n and n.startswith(("lifeline_hospitality/",DIST)),"Unexpected wheel path")
        files={n for n in names if not n.endswith("/")}
        require({DIST+"METADATA",DIST+"WHEEL",DIST+"RECORD","lifeline_hospitality/api.py","lifeline_hospitality/accounting.py"}.issubset(files),"Wheel metadata or application modules missing")
        metadata=z.read(DIST+"METADATA").decode()
        require("\nName: lifeline_hospitality\n" in "\n"+metadata or "\nName: lifeline-hospitality\n" in "\n"+metadata,"Wrong wheel distribution")
        require("\nVersion: 0.1.0\n" in "\n"+metadata,"Wrong wheel version")
        rows=list(csv.reader(io.StringIO(z.read(DIST+"RECORD").decode())))
        require(all(len(r)==3 for r in rows) and len({r[0] for r in rows})==len(rows) and {r[0] for r in rows}==files,"Wheel RECORD coverage mismatch")
        for name,hash_value,size in rows:
            if name==DIST+"RECORD":
                require(not hash_value and not size,"Unexpected RECORD self hash")
                continue
            raw=z.read(name)
            expected_hash="sha256="+base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
            require(hash_value==expected_hash and size==str(len(raw)),"Wheel file digest mismatch")
        return {name:hashlib.sha256(z.read(name)).hexdigest() for name in files if name.startswith("lifeline_hospitality/")}

def install_fixture(root,role,expected):
    # No application code is executed, no database is accessed. The native
    # upgrade/rollback already used these exact bytes. This independently
    # tests the exported package's normal, hash-required pip install.
    folder=root/role
    wheel=folder/FILENAME
    hashes=verify_wheel(wheel,expected)
    with tempfile.TemporaryDirectory() as tmp:
        env=pathlib.Path(tmp)/"venv"
        subprocess.run([sys.executable,"-m","venv",str(env)],check=True,timeout=120)
        py=env/"bin/python"
        subprocess.run([str(py),"-m","pip","--isolated","--disable-pip-version-check","install","--no-index","--no-deps","--no-cache-dir","--require-hashes","-r","requirements.txt"],cwd=folder,check=True,timeout=120)
        code="""import hashlib,importlib.metadata,json,pathlib
d=importlib.metadata.distribution('lifeline_hospitality')
assert d.version=='0.1.0'
print(json.dumps({str(p):hashlib.sha256(d.locate_file(p).read_bytes()).hexdigest() for p in d.files if str(p).startswith('lifeline_hospitality/') and not str(p).endswith('.pyc')}))
"""
        observed=json.loads(subprocess.check_output([str(py),"-I","-c",code],text=True,timeout=30))
        require(observed==hashes,"Installed app bytes differ from tested wheel")
        subprocess.run([str(py),"-m","pip","--isolated","--disable-pip-version-check","check"],check=True,timeout=30)
    return {"role":role,"wheel_sha256":expected,"application_files":len(hashes),"offline_hash_required_install":"PASS","installed_byte_readback":"PASS"}

def main(source,out,failed_source):
    from rollback_pair import verify_pair
    failed_bound=inventory(failed_source)
    failed=json.loads((failed_source/'installation-rehearsal.json').read_text())
    pair=verify_pair(json.loads((source/'installation-rehearsal.json').read_text()),failed)
    require((failed_source/'install-controlled-failure.txt').read_text().strip()=='SYNTHETIC_POST_MIGRATION_ACCEPTANCE_REJECTED','Controlled failure marker missing')
    fb=json.loads((failed_source/'install-prior-backup.json').read_text()); fr=json.loads((failed_source/'install-rollback-restore.json').read_text())
    require(fb['ciphertext_sha256']==fr['ciphertext_sha256'] and fb['tamper_rejected'] is True and fb['key_published'] is False and fr['fresh_schema'] is True,'Failed scenario encrypted restore mismatch')
    for name in ('install-prior-readback.json','install-upgraded-readback.json','install-rollback-readback.json'):
        r=json.loads((failed_source/name).read_text())
        require(r['identical_replays']==100 and r['duplicate_records']==0,'Failed scenario financial replay mismatch')
    for role in ('prior','target'):
        path='application-package-NOT-RELEASE/'+role+'-'+FILENAME
        require(failed_bound.get(path)==failed[role+'_wheel_sha256'],'Failed scenario wheel unbound')
        verify_wheel(failed_source/path,failed[role+'_wheel_sha256'])
    pair.update(failed_source_run=SOURCE_RUN,failed_source_artifact=17095569613,failed_source_manifest_sha256=digest(failed_source/'SHA256SUMS'))
    require(not out.exists(),"Package destination must be new")
    bound=inventory(source)
    rec=json.loads((source/"installation-rehearsal.json").read_text())
    require(rec.get("classification")=="SCOPED_NATIVE_APPLICATION_UPGRADE_ROLLBACK" and rec.get("release_authorized") is False and rec.get("runtime")=="PUBLISHER_BASELINE_ONLY","Wrong source qualification")
    require(rec["prior_commit"]=="65fd292ccdc65ee38372ca635b325f2942d756f46da51582adcdcd9a6dcd51d0" and rec["target_commit"]=="eaf1b4021049d78d134dfb737141eb8ca06c683829107fa35b5b3983ff2bcd48","Wrong source revisions")
    require(rec["upgrade_exit"]==0 and rec["rollback"]==rec["restored_database"]=="PASS" and rec["replays_each_stage"]==100 and rec["duplicates"]==0,"Native rehearsal incomplete")
    before=json.loads((source/"install-prior-backup.json").read_text());after=json.loads((source/"install-rollback-restore.json").read_text())
    require(before["ciphertext_sha256"]==after["ciphertext_sha256"] and before["tamper_rejected"] is True and before["key_published"] is False and after["fresh_schema"] is True,"Encrypted rollback evidence incomplete")
    for name in ("install-prior-readback.json","install-upgraded-readback.json","install-rollback-readback.json"):
        d=json.loads((source/name).read_text())
        require(d["identical_replays"]==100 and d["duplicate_records"]==0,"Native financial readback incomplete")
    out.mkdir()
    rows=[]
    for role in ("prior","target"):
        path="application-package-NOT-RELEASE/"+role+"-"+FILENAME
        expected=rec[role+"_wheel_sha256"]
        require(path in bound and bound[path]==expected,"Unbound rehearsal wheel")
        p=source/path
        verify_wheel(p,expected)
        folder=out/role;folder.mkdir()
        shutil.copyfile(p,folder/FILENAME)
        (folder/"requirements.txt").write_text("./"+FILENAME+" --hash=sha256:"+expected+"\n")
        rows.append(install_fixture(out,role,expected))
    (out/"paired-rollback-review.json").write_text(json.dumps(pair,indent=2)+"\n")
    (out/"native-rehearsal.json").write_text(json.dumps(rec,indent=2)+"\n")
    report={"classification":"SCOPED_INSTALLABLE_APPLICATION_WHEEL_PAIR_NOT_RELEASE","source_run":SOURCE_RUN,"source_artifact":SOURCE_ARTIFACT,"source_manifest_sha256":digest(source/"SHA256SUMS"),"packages":rows,"native_application_upgrade":"PASS","native_encrypted_rollback":"PASS","final_runtime_installer":"NOT_ESTABLISHED","physical_host":"NOT_RUN","production_key_custody":"NOT_RUN","release_authorized":False}
    (out/"package-evidence.json").write_text(json.dumps(report,indent=2)+"\n")
    (out/"README.txt").write_text("LIFELINE V4 APPLICATION WHEEL PAIR - NOT A PRODUCTION RELEASE\n\nBoth wheels preserve the exact bytes used in the native synthetic upgrade and encrypted rollback rehearsal. The prior/target directories preserve valid wheel filenames and SHA256-pinned requirements. To verify the package, run sha256sum -c SHA256SUMS from its root. Installation was tested only in disposable virtual environments and the publisher-based synthetic native fixture. This package does not include a final Ubuntu runtime, database, customer configuration, credentials, or production authorization. Do not install onto a customer site. A real upgrade requires verified compatible runtime, approved maintenance window, encrypted backup and independent reconciliation.\n")
    files=sorted(p for p in out.rglob("*") if p.is_file())
    (out/"SHA256SUMS").write_text("".join(digest(p)+"  "+p.relative_to(out).as_posix()+"\n" for p in files))
    inventory(out)
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    require(len(sys.argv)==4,"Expected successful source, new package path and failed source")
    main(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
