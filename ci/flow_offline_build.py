"""Build exact publisher Flow source with lock-integrity npm acquisition and offline wheel hooks."""
import base64,hashlib,json,os,pathlib,pwd,re,shutil,subprocess,tempfile,urllib.parse,zipfile
from packaging.utils import parse_wheel_filename
from packaging.version import Version
ROOT=pathlib.Path.cwd()
OUT=ROOT/"flow-build-evidence";OUT.mkdir(exist_ok=True)
SRC=ROOT/"publisher-lock/apps/frappe-flow"
LOCK_SHA="c68cfca105d31022cebe2cef6c6dda461d22046f3dffe728e6a8309f30eb601a"
HOOK_SHA="a463cc38a1af8f485c661f4f7337d12eb6de9b20a8e1c54e8886a3e274d351ca"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(v,m):
    if not v:raise ValueError(m)
def checked_lock(path):
    require(sha(path)==LOCK_SHA,"Exact publisher npm lock required")
    lock=json.loads(path.read_text())
    require(lock.get("lockfileVersion") in (2,3) and isinstance(lock.get("packages"),dict),"Unsupported lock format")
    count=0
    for name,item in lock["packages"].items():
        if not name or name in {"app","core"}:continue
        require(not pathlib.PurePosixPath(name).is_absolute() and ".." not in pathlib.PurePosixPath(name).parts,"Invalid lock path")
        if item.get("link"):
            require(item.get("resolved") in {"app","core"},"Unexpected workspace link")
            continue
        url=urllib.parse.urlsplit(item.get("resolved",""))
        require(url.scheme=="https" and url.hostname=="registry.npmjs.org" and not(url.username or url.password or url.query or url.fragment) and url.port in (None,443),"Unexpected npm registry origin: "+name)
        integrity=item.get("integrity","")
        require(integrity.startswith("sha512-") and len(base64.b64decode(integrity[7:],validate=True))==64,"Missing SHA512 integrity: "+name)
        count+=1
    require(count>0,"Empty registry inventory")
    return count
def main():
    require(os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863","Authorized CI only")
    manifest=json.loads((ROOT/"publisher-lock/apps-manifest.json").read_text())["frappe-flow"]
    for entry in manifest:
        p=SRC/entry["path"]
        require(p.resolve().is_relative_to(SRC.resolve()) and p.is_file() and sha(p)==entry["sha256"],"Recovered source mismatch")
    require(sha(SRC/"hatch_build.py")==HOOK_SHA,"Build hook mismatch")
    count=checked_lock(SRC/"ui/package-lock.json")
    shutil.copyfile(SRC/"ui/package-lock.json",OUT/"package-lock.json")
    account=pwd.getpwnam("nobody")
    with tempfile.TemporaryDirectory(prefix="lifeline-flow-build-") as tmp:
        root=pathlib.Path(tmp);os.chown(root,account.pw_uid,account.pw_gid)
        src=root/"source";shutil.copytree(SRC,src)
        cache=root/"npm-cache";cache.mkdir()
        wheel_dir=root/"wheel";wheel_dir.mkdir()
        for p in [src,*src.rglob("*"),cache,wheel_dir]:os.chown(p,account.pw_uid,account.pw_gid)
        # npm 9 rejects using one path for both config layers.
        for name in ("user.npmrc","global.npmrc"):
            p=root/name;p.write_text("");os.chown(p,account.pw_uid,account.pw_gid);p.chmod(0o600)
        restricted=["setpriv",f"--reuid={account.pw_uid}",f"--regid={account.pw_gid}","--clear-groups","--no-new-privs","env","-i","PATH=/usr/bin:/bin","HOME="+str(root),"SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt","npm_config_cache="+str(cache),"npm_config_registry=https://registry.npmjs.org","npm_config_audit=false","npm_config_fund=false","npm_config_update_notifier=false","npm_config_userconfig="+str(root/"user.npmrc"),"npm_config_globalconfig="+str(root/"global.npmrc"),"PIP_NO_INDEX=1","PIP_DISABLE_PIP_VERSION_CHECK=1"]
        def execute(label,command,cwd,offline=False):
            prefix=(["unshare","--net","--"] if offline else [])+restricted
            if offline:prefix=prefix+["npm_config_offline=true"]
            result=subprocess.run(prefix+command,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=420)
            (OUT/(label+".log")).write_text(result.stdout)
            if result.returncode:
                print(label+" failed:\n"+result.stdout[-5000:],flush=True)
                raise SystemExit(result.returncode)
            print(label+" passed",flush=True)
        execute("npm-version",["npm","--version"],src)
        execute("node-version",["node","--version"],src)
        # Populate content-addressed cache under a non-root identity with all
        # lifecycle scripts disabled during the only networked stage.
        execute("npm-locked-acquisition",["npm","ci","--ignore-scripts","--no-audit","--no-fund"],src/"ui")
        require(sha(src/"ui/package-lock.json")==LOCK_SHA,"Lock changed during acquisition")
        # Execute the actual publisher Hatch hook with no network. It performs
        # npm ci and the genuine app workspace build. Never fake PKG-INFO.
        execute("publisher-wheel",["/usr/bin/python3.14","-m","pip","wheel","--no-index","--no-deps","--no-build-isolation","--wheel-dir",str(wheel_dir),str(src)],src,offline=True)
        require(sha(src/"ui/package-lock.json")==LOCK_SHA,"Lock changed during build")
        require(sha(src/"hatch_build.py")==HOOK_SHA,"Build hook changed")
        wheels=list(wheel_dir.glob("*.whl"));require(len(wheels)==1,"One publisher wheel required")
        wheel=wheels[0];name,version,_,_=parse_wheel_filename(wheel.name)
        require(name=="frappe-flow" and version==Version("0.1.30"),"Wrong wheel identity")
        with zipfile.ZipFile(wheel) as z:
            names=z.namelist()
            require(z.testzip() is None,"Wheel integrity failed")
            require("flow_harness/server/webui/index.html" in names,"Missing packaged web UI")
            assets=[{"path":n,"sha256":hashlib.sha256(z.read(n)).hexdigest(),"bytes":z.getinfo(n).file_size} for n in names if n.startswith("flow_harness/server/webui/") and not n.endswith("/")]
            require(any(x["path"].endswith(".js") for x in assets),"Missing JavaScript bundle")
        target=OUT/wheel.name;shutil.copyfile(wheel,target)
        report={"classification":"EXACT_FLOW_SOURCE_OFFLINE_PUBLISHER_WHEEL","npm_registry_lock_entries":count,"npm_lock_sha256":LOCK_SHA,"publisher_hook_sha256":HOOK_SHA,"wheel":target.name,"wheel_sha256":sha(target),"webui_assets":assets,"security_scan":"NOT_RUN","release_authorized":False}
        (OUT/"report.json").write_text(json.dumps(report,indent=2))
        print(json.dumps(report,indent=2))
if __name__=="__main__":main()
