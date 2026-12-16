"""Install recovered exact public package closure in an isolated Ubuntu venv."""
import hashlib,importlib.metadata,json,os,pathlib,subprocess,sys,tomllib
from packaging.utils import parse_wheel_filename,canonicalize_name
from packaging.version import Version
ROOT=pathlib.Path.cwd()
OUT=ROOT/"install-evidence";OUT.mkdir(exist_ok=True)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(cmd,**kw):
    return subprocess.run(cmd,check=True,**kw)
def verify(p,expected):
    if sha(p)!=expected:raise ValueError("Artifact digest mismatch: "+p.name)
def main():
    lock=json.loads((ROOT/"publisher-lock/lock.json").read_text())
    expected={x["name"]:x["version"] for x in lock["packages"]}
    wheels={}
    def add(p,h):
        verify(p,h);n,v,_,_=parse_wheel_filename(p.name)
        if n not in expected or Version(expected[n])!=v or n in wheels:raise ValueError("Unexpected wheel: "+p.name)
        wheels[n]=(p,h)
    for r in json.loads((ROOT/"wheel-evidence/report.json").read_text())["results"]:
        if r["status"]=="WHEEL_BYTES_VERIFIED":add(ROOT/"wheel-evidence/wheels"/r["filename"],r["sha256"])
    for r in json.loads((ROOT/"source-build-evidence/report.json").read_text())["results"]:
        if r["status"]!="SOURCE_WHEEL_BUILT":raise ValueError("Incomplete source builds")
        add(ROOT/"source-build-evidence"/r["wheel"],r["wheel_sha256"])
    app_manifest=json.loads((ROOT/"publisher-lock/apps-manifest.json").read_text())
    for name,records in app_manifest.items():
        src=ROOT/"publisher-lock/apps"/name
        for r in records:verify(src/r["path"],r["sha256"])
        build=tomllib.loads((src/"pyproject.toml").read_text()).get("build-system",{})
        print(json.dumps({"app":name,"build_system":build}),flush=True)
    # Repack only actual publisher pure-Python fork files; preserve license and
    # provenance. Not a source rebuild. wheel pack recomputes RECORD.
    repacked=OUT/"repacked";repacked.mkdir()
    for name in ("gunicorn","pypika"):
        rows=json.loads((ROOT/f"publisher-lock/{name}-fork-manifest.json").read_text())["files"]
        src=ROOT/"publisher-lock/forks"/name
        for r in rows:verify(src/r["path"],r["sha256"])
        run(["/usr/bin/python3.14","-m","wheel","pack",str(src),"--dest-dir",str(repacked)])
        candidates=[p for p in repacked.glob("*.whl") if parse_wheel_filename(p.name)[0]==name]
        if len(candidates)!=1:raise ValueError("Missing repacked fork")
        add(candidates[0],sha(candidates[0]))
    # Build all three exact recovered application sources without network access
    # using signed OS build backends. Run build scripts as an unprivileged user.
    built_apps=[]
    import pwd,tempfile,shutil
    account=pwd.getpwnam("nobody")
    with tempfile.TemporaryDirectory(prefix="lifeline-app-build-") as tmp:
        build_root=pathlib.Path(tmp)
        os.chown(build_root,account.pw_uid,account.pw_gid)
        for name in ("frappe","erpnext"):
            src=ROOT/"publisher-lock/apps"/name
            workspace=build_root/name
            shutil.copytree(src,workspace)
            for path in [workspace,*workspace.rglob("*")]:
                os.chown(path,account.pw_uid,account.pw_gid)
            destination=build_root/(name+"-wheel");destination.mkdir()
            os.chown(destination,account.pw_uid,account.pw_gid)
            cmd=["unshare","--net","--","setpriv",f"--reuid={account.pw_uid}",f"--regid={account.pw_gid}","--clear-groups","--no-new-privs","env","-i","PATH=/usr/bin:/bin","HOME="+str(workspace),"PIP_NO_INDEX=1","PIP_DISABLE_PIP_VERSION_CHECK=1","PYTHONNOUSERSITE=1","/usr/bin/python3.14","-m","pip","wheel","--no-index","--no-deps","--no-build-isolation","--wheel-dir",str(destination),str(workspace)]
            result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=300)
            (OUT/(name+"-source-build.log")).write_text(result.stdout)
            if result.returncode:
                print(f"Source build failed for {name}:\n"+result.stdout[-6000:],flush=True)
                raise SystemExit("Publisher application build failed")
            found=list(destination.glob("*.whl"))
            if len(found)!=1:raise ValueError("Missing app wheel "+name)
            target=repacked/found[0].name;shutil.copyfile(found[0],target)
            add(target,sha(target))
            built_apps.append({"application":name,"wheel":target.name,"sha256":sha(target),"bytes":target.stat().st_size})
            (OUT/"application-build-manifest.json").write_text(json.dumps(built_apps,indent=2))
            print(json.dumps(built_apps[-1]),flush=True)
    flow=json.loads((ROOT/"flow-build-evidence/report.json").read_text())
    if flow["classification"]!="EXACT_FLOW_SOURCE_OFFLINE_PUBLISHER_WHEEL" or not flow["webui_assets"]:raise ValueError("Unqualified Flow wheel")
    add(ROOT/"flow-build-evidence"/flow["wheel"],flow["wheel_sha256"])
    built_apps.append({"application":"frappe-flow","wheel":flow["wheel"],"sha256":flow["wheel_sha256"]})
    (OUT/"application-build-manifest.json").write_text(json.dumps(built_apps,indent=2))
    venv=ROOT/"qualified-venv"
    run(["/usr/bin/python3.14","-m","venv",str(venv)])
    py=venv/"bin/python"
    req=OUT/"requirements.txt"
    req.write_text("".join(f"{p.as_uri()} --hash=sha256:{h}\n" for p,h in wheels.values()))
    run([str(py),"-m","pip","--isolated","install","--no-index","--no-deps","--require-hashes","-r",str(req)])
    # Independently verify all exact installed versions. This is not a site install.
    installed=json.loads(subprocess.check_output([str(py),"-c","import importlib.metadata,json;print(json.dumps({d.metadata['Name']:d.version for d in importlib.metadata.distributions()}))"],text=True))
    canonical={canonicalize_name(k):v for k,v in installed.items()}
    if any(Version(canonical[n])!=Version(expected[n]) for n in wheels):raise ValueError("Installed version mismatch")
    run([str(py),"-c","import MySQLdb,docopt,googlemaps,plaid,pyqrcode,rauth,gunicorn,pypika,frappe,erpnext; print('Native and application imports verified')"])
    p=subprocess.run([str(py),"-m","pip","check"],capture_output=True,text=True)
    (OUT/"pip-check.txt").write_text(p.stdout+p.stderr)
    report={"classification":"UBUNTU_INSTALLED_RECOVERED_DEPENDENCIES","installed_exact":len(wheels),"expected":len(expected),"missing":sorted(set(expected)-set(wheels)),"publisher_app_build":"PASS_SCOPED","native_site":"NOT_RUN","pip_check_exit":p.returncode,"independent_scanners":"NOT_RUN","release_authorized":False}
    (OUT/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
    if set(expected)!=set(wheels) or p.returncode:raise SystemExit(1)
if __name__=="__main__":main()
