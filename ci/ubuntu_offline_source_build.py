"""Recover exact public sdists and build offline as a restricted runner user."""
import hashlib,json,os,pathlib,subprocess,sys
from packaging.utils import canonicalize_name,parse_sdist_filename,parse_wheel_filename
from packaging.version import Version
from packaging.tags import sys_tags
from ubuntu_wheel_resolution import request, MAX_METADATA, HEX
ROOT=pathlib.Path("/work")
TARGETS={"docopt":"0.6.2","googlemaps":"4.10.0","mysqlclient":"2.2.7","plaid-python":"7.2.1","pyqrcode":"1.2.1","rauth":"0.7.3"}
LIMIT=64*1024*1024
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def acquire():
    out=ROOT/"sources";out.mkdir()
    rows=[]
    for name,version in TARGETS.items():
        with request(f"https://pypi.org/pypi/{name}/{version}/json","pypi.org") as r: raw=r.read(MAX_METADATA+1)
        if len(raw)>MAX_METADATA:raise ValueError("Oversize metadata")
        data=json.loads(raw)
        if canonicalize_name(data["info"]["name"])!=name or Version(data["info"]["version"])!=Version(version):raise ValueError("Source metadata identity")
        candidates=[]
        for f in data["urls"]:
            if f.get("packagetype")!="sdist" or f.get("yanked"):continue
            n,v=parse_sdist_filename(f["filename"])
            if n==name and v==Version(version) and HEX.fullmatch(f["digests"]["sha256"]) and 0<f["size"]<=LIMIT:candidates.append(f)
        if not candidates:raise ValueError("No exact nonyanked source")
        f=sorted(candidates,key=lambda x:x["filename"])[0]
        target=out/f["filename"]
        if target.parent!=out:raise ValueError("Invalid source path")
        with request(f["url"],"files.pythonhosted.org") as r: raw=r.read(f["size"]+1)
        if len(raw)!=f["size"] or hashlib.sha256(raw).hexdigest()!=f["digests"]["sha256"]:raise ValueError("Source digest mismatch")
        target.write_bytes(raw)
        rows.append({"name":name,"version":version,"file":target.name,"sha256":digest(target),"size":len(raw)})
    (ROOT/"source-manifest.json").write_text(json.dumps(rows,indent=2)+"\n")
    print(json.dumps({"classification":"EXACT_REGISTRY_SOURCE_BYTES_VERIFIED","count":len(rows),"release_authorized":False}))
def build():
    if os.getuid()==0:raise ValueError("Non-root build required")
    src=ROOT/"sources";out=ROOT/"built";out.mkdir()
    rows=json.loads((ROOT/"source-manifest.json").read_text())
    if {x["name"]:x["version"] for x in rows}!=TARGETS or len(rows)!=len(TARGETS):raise ValueError("Unexpected source manifest")
    result=[]
    for row in rows:
        path=src/row["file"]
        if path.parent!=src or not path.is_file() or path.is_symlink() or digest(path)!=row["sha256"]:raise ValueError("Input source hash mismatch")
        dst=out/row["name"];dst.mkdir()
        p=subprocess.run([sys.executable,"-m","pip","--isolated","wheel","--no-deps","--no-index","--no-build-isolation","--wheel-dir",str(dst),str(path)],capture_output=True,text=True,timeout=240)
        (out/(row["name"]+".log")).write_text(p.stdout+p.stderr)
        wheels=list(dst.glob("*.whl"))
        if p.returncode or len(wheels)!=1:
            result.append({**row,"status":"BUILD_FAILED","exit":p.returncode});continue
        wheel=wheels[0];n,v,_,tags=parse_wheel_filename(wheel.name)
        if n!=row["name"] or v!=Version(row["version"]) or not tags.intersection(set(sys_tags())):raise ValueError("Wheel metadata mismatch")
        result.append({**row,"status":"SOURCE_WHEEL_BUILT","wheel":wheel.name,"wheel_sha256":digest(wheel)})
    report={"classification":"OFFLINE_EXACT_REGISTRY_WHEEL_BUILD","results":result,"release_authorized":False,"native_site":"NOT_RUN","independent_scanners":"NOT_RUN"}
    (ROOT/"source-build-report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    if any(x["status"]!="SOURCE_WHEEL_BUILT" for x in result):raise SystemExit(1)
if __name__=="__main__":
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact acquisition or build stage required")
