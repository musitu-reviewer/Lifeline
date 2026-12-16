"""Build the six exact registry sdists discovered in job 19024020246.
Public publisher digests, non-root offline builds, no production deployment.
"""
import hashlib, json, os, pathlib, pwd, shutil, subprocess, tempfile, zipfile
from packaging.utils import canonicalize_name, parse_wheel_filename, parse_sdist_filename
from packaging.version import Version
from packaging.tags import sys_tags
from ubuntu_wheel_resolution import request, MAX_METADATA, HEX

OUT=pathlib.Path("opencv-source-evidence")
TARGETS={"opencv-python-headless":"5.1.0.95"}
MAX_SOURCE=256*1024*1024

def build(name,version,root):
    with request(f"https://pypi.org/pypi/{name}/{version}/json","pypi.org") as r:
        raw=r.read(MAX_METADATA+1)
    if len(raw)>MAX_METADATA:raise ValueError("Metadata too large")
    data=json.loads(raw)
    if canonicalize_name(data["info"]["name"])!=name or Version(data["info"]["version"])!=Version(version):raise ValueError("Metadata identity")
    candidates=[]
    for f in data["urls"]:
        if f.get("packagetype")!="sdist" or f.get("yanked"):continue
        fn=f["filename"]
        n,v=parse_sdist_filename(fn)
        if n==name and v==Version(version) and HEX.fullmatch(f["digests"]["sha256"]) and 0<f["size"]<=MAX_SOURCE:candidates.append(f)
    if not candidates:raise ValueError("No verified source")
    f=sorted(candidates,key=lambda x:x["filename"])[0]
    src=root/f["filename"]
    with request(f["url"],"files.pythonhosted.org") as r:
        raw=r.read(f["size"]+1)
    if len(raw)!=f["size"] or hashlib.sha256(raw).hexdigest()!=f["digests"]["sha256"]:raise ValueError("Source digest")
    src.write_bytes(raw)
    work=root/"work";work.mkdir()
    account=pwd.getpwnam("nobody")
    os.chown(root,account.pw_uid,account.pw_gid);os.chown(work,account.pw_uid,account.pw_gid)
    cmd=["unshare","--net","--","setpriv",f"--reuid={account.pw_uid}",f"--regid={account.pw_gid}","--clear-groups","--no-new-privs","env","-i","PATH=/usr/bin:/bin","HOME="+str(work),"PIP_NO_INDEX=1","PIP_DISABLE_PIP_VERSION_CHECK=1","PYTHONNOUSERSITE=1","ENABLE_HEADLESS=1","ENABLE_CONTRIB=0","CMAKE_BUILD_PARALLEL_LEVEL=2","CMAKE_ARGS=-DWITH_FFMPEG=ON -DWITH_IPP=OFF -DWITH_ITT=OFF -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF","/usr/bin/python3.14","-m","pip","wheel","--no-deps","--no-build-isolation","--no-index","--wheel-dir",str(work),str(src)]
    run=subprocess.run(cmd,cwd=work,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=2100)
    (OUT/(name+".log")).write_text(run.stdout)
    if run.returncode:
        print(f"Offline build diagnostic for {name}:\n"+run.stdout[-5000:],flush=True)
        return {"name":name,"version":version,"source_sha256":f["digests"]["sha256"],"status":"BUILD_FAILED","exit":run.returncode}
    wheels=list(work.glob("*.whl"))
    if len(wheels)!=1:raise ValueError("Unexpected wheel count")
    wheel=wheels[0];n,v,_,tags=parse_wheel_filename(wheel.name)
    if n!=name or v!=Version(version) or not tags.intersection(set(sys_tags())):raise ValueError("Wheel identity or compatibility")
    with zipfile.ZipFile(wheel) as z:
        if not any(x.endswith(".dist-info/METADATA") for x in z.namelist()):raise ValueError("Missing wheel metadata")
        if z.testzip():raise ValueError("Invalid wheel")
    dst=OUT/wheel.name;shutil.copyfile(wheel,dst)
    return {"name":name,"version":version,"status":"SOURCE_WHEEL_BUILT","source_filename":f["filename"],"source_sha256":f["digests"]["sha256"],"wheel":dst.name,"wheel_sha256":hashlib.sha256(dst.read_bytes()).hexdigest(),"wheel_bytes":dst.stat().st_size}

def main():
    OUT.mkdir(exist_ok=True)
    if os.environ.get("CI_PROJECT_ID")!="90373863" or os.environ.get("CI")!="true":raise SystemExit("Project CI required")
    if subprocess.run(["unshare","--net","--","true"],capture_output=True).returncode:raise SystemExit("Offline build namespace unavailable")
    rows=[]
    for name,version in TARGETS.items():
        try:
            with tempfile.TemporaryDirectory(prefix="lifeline-sdist-") as d:
                rows.append(build(name,version,pathlib.Path(d)))
        except Exception as exc:rows.append({"name":name,"version":version,"status":"BUILD_ERROR","error":type(exc).__name__})
        print(json.dumps(rows[-1]),flush=True)
    report={"classification":"EXACT_SDIST_OFFLINE_WHEEL_BUILD_ONLY","results":rows,"runtime_import":"NOT_RUN","security_scans":"NOT_RUN","release_authorized":False}
    (OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    raise SystemExit(0 if all(x["status"]=="SOURCE_WHEEL_BUILT" for x in rows) else 1)
if __name__=="__main__":main()
