"""Integrate exact recovered public Python dependencies in disposable Ubuntu CI."""
import base64,hashlib,json,os,pathlib,subprocess,sys,urllib.parse,zipfile
from packaging.utils import parse_wheel_filename,canonicalize_name
from packaging.version import Version
from packaging.tags import sys_tags
ROOT=pathlib.Path("/work")
LOCK=ROOT/"publisher-lock"
OUT=ROOT/"integration-evidence"
FLOW_LOCK="c68cfca105d31022cebe2cef6c6dda461d22046f3dffe728e6a8309f30eb601a"
FLOW_HOOK="a463cc38a1af8f485c661f4f7337d12eb6de9b20a8e1c54e8886a3e274d351ca"
def require(v,m):
    if not v:raise ValueError(m)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def load(p):return json.loads(p.read_text())
def check_files(root,rows):
    for row in rows:
        p=root/row["path"]
        require(p.resolve().is_relative_to(root.resolve()) and p.is_file() and not p.is_symlink() and sha(p)==row["sha256"],"Recovered source hash mismatch")
def run(label,cmd,cwd=ROOT,env=None):
    result=subprocess.run(cmd,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=600)
    # Inputs are public packages only; raw logs stay in ephemeral scratch.
    (ROOT/(label+".log")).write_text(result.stdout)
    print(json.dumps({"stage":label,"exit":result.returncode}),flush=True)
    if result.returncode:
        # Report only a bounded diagnostic from public package build output.
        print(result.stdout[-3500:],flush=True)
        raise SystemExit(result.returncode)
def flow_source():
    root=LOCK/"apps/frappe-flow"
    require(sha(root/"hatch_build.py")==FLOW_HOOK,"Flow hook identity")
    path=root/"ui/package-lock.json"
    require(sha(path)==FLOW_LOCK,"Flow lock identity")
    data=load(path);require(data.get("lockfileVersion") in (2,3),"Flow lock format")
    count=0
    for name,item in data["packages"].items():
        if not name or name in {"app","core"}:continue
        p=pathlib.PurePosixPath(name)
        require(not p.is_absolute() and ".." not in p.parts,"Invalid lock path")
        if item.get("link"):
            require(item.get("resolved") in {"app","core"},"Unexpected workspace link")
            continue
        url=urllib.parse.urlsplit(item.get("resolved",""))
        require(url.scheme=="https" and url.hostname=="registry.npmjs.org" and not(url.username or url.password or url.query or url.fragment) and url.port in (None,443),"Unexpected registry")
        integrity=item.get("integrity","")
        require(integrity.startswith("sha512-") and len(base64.b64decode(integrity[7:],validate=True))==64,"Missing lock integrity")
        count+=1
    require(count>0,"Empty Flow registry lock")
    return root,count
def environment(offline=False):
    env=dict(os.environ)
    env.update(HOME=str(ROOT),npm_config_cache=str(ROOT/"npm-cache"),npm_config_registry="https://registry.npmjs.org",npm_config_audit="false",npm_config_fund="false",npm_config_update_notifier="false",npm_config_userconfig=str(ROOT/"user.npmrc"),npm_config_globalconfig=str(ROOT/"global.npmrc"),PIP_NO_INDEX="1",PIP_DISABLE_PIP_VERSION_CHECK="1",PYTHONNOUSERSITE="1")
    if offline:env["npm_config_offline"]="true"
    return env
def acquire():
    manifests=load(LOCK/"apps-manifest.json")
    check_files(LOCK/"apps/frappe-flow",manifests["frappe-flow"])
    root,count=flow_source()
    for name in ("user.npmrc","global.npmrc"):(ROOT/name).write_text("")
    run("flow-locked-acquisition",["npm","ci","--ignore-scripts","--no-audit","--no-fund"],root/"ui",environment())
    require(sha(root/"ui/package-lock.json")==FLOW_LOCK,"Flow lock changed")
    (OUT/"flow-acquisition.json").write_text(json.dumps({"registry_entries":count,"lock_sha256":FLOW_LOCK,"scripts_executed":False}))
def integrate():
    expected={row["name"]:row["version"] for row in load(LOCK/"lock.json")["packages"]}
    require(len(expected)==226,"Unexpected publisher distribution count")
    wheels={}
    def add(path,digest):
        require(path.is_file() and sha(path)==digest,"Wheel hash mismatch")
        name,version,_,tags=parse_wheel_filename(path.name)
        require(name in expected and version==Version(expected[name]) and name not in wheels and tags.intersection(set(sys_tags())),"Unexpected wheel identity")
        with zipfile.ZipFile(path) as archive:require(archive.testzip() is None,"Invalid wheel")
        wheels[name]=(path,digest)
    for row in load(ROOT/"wheel-evidence/report.json")["results"]:
        if row["status"]=="WHEEL_BYTES_VERIFIED":add(ROOT/"wheel-evidence/wheels"/row["filename"],row["sha256"])
    require(len(wheels)==215,"Incomplete registry wheel closure")
    for row in load(ROOT/"source-build-report.json")["results"]:
        require(row["status"]=="SOURCE_WHEEL_BUILT","Incomplete source wheel")
        add(ROOT/"built"/row["name"]/row["wheel"],row["wheel_sha256"])
    require(len(wheels)==221,"Incomplete source closure")
    manifests=load(LOCK/"apps-manifest.json")
    for name,rows in manifests.items():check_files(LOCK/"apps"/name,rows)
    for name in ("gunicorn","pypika"):
        manifest=load(LOCK/(name+"-fork-manifest.json"))
        check_files(LOCK/"forks"/name,manifest["files"])
        dst=ROOT/("wheel-"+name);dst.mkdir()
        run("repack-"+name,[sys.executable,"-m","wheel","pack",str(LOCK/"forks"/name),"--dest-dir",str(dst)])
        candidates=list(dst.glob("*.whl"));require(len(candidates)==1,"Expected one fork wheel")
        add(candidates[0],sha(candidates[0]))
    for name in ("frappe","erpnext","frappe-flow"):
        src=LOCK/"apps"/name
        dst=ROOT/("wheel-"+name);dst.mkdir()
        if name=="frappe-flow":flow_source()
        run("build-"+name,[sys.executable,"-m","pip","--isolated","wheel","--no-deps","--no-index","--no-build-isolation","--wheel-dir",str(dst),str(src)],src,environment(True))
        candidates=list(dst.glob("*.whl"));require(len(candidates)==1,"Expected one application wheel")
        wheel=candidates[0]
        if name=="frappe-flow":
            flow_source()
            with zipfile.ZipFile(wheel) as z:
                require("flow_harness/server/webui/index.html" in z.namelist() and any(x.startswith("flow_harness/server/webui/") and x.endswith(".js") for x in z.namelist()),"Missing genuine Flow web assets")
        add(wheel,sha(wheel))
        (OUT/"built-wheel-hashes.json").write_text(json.dumps({k:v[1] for k,v in wheels.items()},indent=2))
    require(set(expected)==set(wheels),"Incomplete exact wheel closure")
    venv=ROOT/"qualified-venv"
    run("venv",[sys.executable,"-m","venv",str(venv)])
    py=venv/"bin/python"
    req=ROOT/"requirements.txt"
    req.write_text("".join(f"{path.as_uri()} --hash=sha256:{digest}\n" for path,digest in wheels.values()))
    run("install",[str(py),"-m","pip","--isolated","install","--no-index","--no-deps","--require-hashes","-r",str(req)])
    observed=json.loads(subprocess.check_output([str(py),"-c","import importlib.metadata,json;print(json.dumps({d.metadata['Name']:d.version for d in importlib.metadata.distributions()}))"],text=True))
    canonical={canonicalize_name(k):v for k,v in observed.items()}
    require(all(n in canonical and Version(canonical[n])==Version(v) for n,v in expected.items()),"Installed distribution version mismatch")
    run("pip-check",[str(py),"-m","pip","check"])
    run("native-imports",[str(py),"-c","import MySQLdb,docopt,googlemaps,plaid,pyqrcode,rauth,gunicorn,pypika,frappe,erpnext;print('Native imports verified')"])
    report={"classification":"SCOPED_UBUNTU_EXACT_PYTHON_INSTALL","expected":len(expected),"installed_exact":len(expected),"extra_distributions":sorted(set(canonical)-set(expected)),"pip_check":"PASS","native_imports":"PASS","flow_web_assets":"PASS","full_runtime_scan":"NOT_RUN","native_site":"NOT_RUN","release_authorized":False}
    (OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    require(os.getuid()!=0,"Non-root build required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["integrate"]:integrate()
    else:raise SystemExit("Unknown stage")
