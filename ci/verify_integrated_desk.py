"""Read-only verification of rebuilt Desk and Bench bytes inside the combined image."""
import hashlib,importlib.metadata,json,os,pathlib,subprocess,sys,urllib.parse

def require(ok,message):
    if not ok:raise ValueError(message)
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
root=pathlib.Path("/work/bench")
evidence=pathlib.Path(sys.argv[1])
require(os.getuid()!=0 and root.is_dir(),"Non-root combined image required")
report=json.loads((evidence/"report.json").read_text())
require(report["classification"]=="SCOPED_UBUNTU_NATIVE_DESK_BUILD" and report["release_authorized"] is False and report["bench_cli"]=="PASS","Unexpected source build scope")
require(report["bundles"]==report["publisher_bundle_names"]==86 and not report["missing_publisher_bundle_names"],"Incomplete source asset coverage")
assets=root/"sites/assets"
manifest=assets/"assets.json"
require(sha(manifest)==report["asset_manifest_sha256"],"Integrated asset manifest differs")
names=json.loads(manifest.read_text())
expected=json.loads((evidence/"assets-manifest.json").read_text())
require(len(names)==len(expected)==86 and len({row["name"] for row in expected})==86,"Unexpected asset count")
for row in expected:
    url=urllib.parse.urlsplit(names[row["name"]])
    require(not(url.scheme or url.netloc) and url.path.startswith("/assets/"),"Unexpected asset URL")
    p=(assets/url.path.removeprefix("/assets/")).resolve()
    require(p.is_relative_to(root.resolve()) and p.is_file(),"Integrated asset missing")
    require(p.stat().st_size==row["bytes"] and sha(p)==row["sha256"],"Integrated asset bytes differ")
env={"HOME":"/home/lifeline","LANG":"C.UTF-8","PATH":"/work/bench-venv/bin:/opt/node/bin:/usr/local/bin:/usr/bin:/bin","PYTHONNOUSERSITE":"1"}
bench="/work/bench-venv/bin/bench"
py="/work/bench-venv/bin/python"
version=subprocess.check_output([bench,"--version"],text=True,env=env,cwd="/work").strip()
require(version==report["bench_version"]=="5.31.1","Bench CLI version mismatch")
subprocess.check_output([py,"-m","pip","check"],text=True,env=env)
inventory=json.loads(subprocess.check_output([py,"-c","import importlib.metadata,json;print(json.dumps(sorted({(d.metadata['Name'],d.version) for d in importlib.metadata.distributions()})))"],text=True,env=env))
nodes=set()
for directory,dirs,files in os.walk(root/"apps",followlinks=False):
    p=pathlib.Path(directory)
    if "package.json" not in files:continue
    installed=p.parent.name=="node_modules" or (p.parent.name.startswith("@") and p.parent.parent.name=="node_modules")
    if not installed:continue
    m=json.loads((p/"package.json").read_text())
    name,ver=m.get("name"),m.get("version")
    require(isinstance(name,str) and isinstance(ver,str) and name and ver,"Installed Node package identity missing")
    nodes.add((name,ver))
require(nodes and inventory,"Missing installed package inventory")
print(json.dumps({"classification":"SCOPED_COMBINED_DESK_BENCH_RUNTIME","bundles":86,"asset_byte_match":"PASS","bench_version":version,"bench_pip_check":"PASS","bench_python_inventory":inventory,"node_inventory":sorted(nodes),"native_site":"NOT_RUN","release_authorized":False}))
