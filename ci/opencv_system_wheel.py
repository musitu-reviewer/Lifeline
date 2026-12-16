"""Build the exact OpenCV headless version without re-bundling FFmpeg."""
import hashlib,json,os,pathlib,shutil,subprocess,sys,zipfile
from packaging.utils import canonicalize_name,parse_wheel_filename,parse_sdist_filename
from packaging.version import Version
from packaging.tags import sys_tags
from ubuntu_wheel_resolution import request,MAX_METADATA,HEX
ROOT=pathlib.Path("/work")
OUT=ROOT/"opencv-evidence"
NAME="opencv-python-headless"
VERSION="5.1.0.95"
MAX=350*1024*1024
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(v,msg):
    if not v:raise ValueError(msg)
def metadata(name,version):
    with request(f"https://pypi.org/pypi/{name}/{version}/json","pypi.org") as r:raw=r.read(MAX_METADATA+1)
    require(len(raw)<=MAX_METADATA,"Metadata exceeds limit")
    m=json.loads(raw)
    require(canonicalize_name(m["info"]["name"])==name and Version(m["info"]["version"])==Version(version),"Registry identity mismatch")
    return m["urls"]
def download(row,dst):
    path=dst/row["filename"];require(path.parent==dst and not path.exists(),"Invalid file destination")
    require(0<row["size"]<=MAX and HEX.fullmatch(row["digests"]["sha256"]),"Invalid registry hash/size")
    n=0;h=hashlib.sha256()
    with request(row["url"],"files.pythonhosted.org") as r,path.open("xb") as f:
        while data:=r.read(1024*1024):
            n+=len(data);require(n<=row["size"],"Registry size exceeded")
            h.update(data);f.write(data)
    require(n==row["size"] and h.hexdigest()==row["digests"]["sha256"],"Registry artifact mismatch")
    return path
def run(label,args,env=None,timeout=1200,cwd=ROOT):
    p=subprocess.run(args,env=env,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout)
    (ROOT/(label+".log")).write_text(p.stdout)
    print(json.dumps({"stage":label,"exit":p.returncode}),flush=True)
    if p.returncode:
        print(p.stdout[-5000:],flush=True)
        raise SystemExit(p.returncode)
    return p.stdout
def wheel_manifest(directory):
    result=[]
    for p in sorted(directory.glob("*.whl")):
        name,version,_,tags=parse_wheel_filename(p.name)
        require(tags.intersection(set(sys_tags())),"Incompatible build wheel")
        rows=[r for r in metadata(name,str(version)) if r["filename"]==p.name and not r.get("yanked")]
        require(len(rows)==1 and rows[0]["size"]==p.stat().st_size and rows[0]["digests"]["sha256"]==sha(p),"Wheel not bound to exact public registry metadata")
        result.append({"name":name,"version":str(version),"file":p.name,"sha256":sha(p)})
    require(result and len({r["name"] for r in result})==len(result),"Invalid dependency wheel manifest")
    return result
def acquire():
    src=ROOT/"source";src.mkdir()
    rows=metadata(NAME,VERSION)
    sdists=[r for r in rows if r.get("packagetype")=="sdist" and not r.get("yanked")]
    require(len(sdists)==1 and parse_sdist_filename(sdists[0]["filename"])==(NAME,Version(VERSION)),"Exact OpenCV source absent")
    source=download(sdists[0],src)
    (OUT/"source.json").write_text(json.dumps({"name":NAME,"version":VERSION,"file":source.name,"sha256":sha(source)},indent=2))
    # Build dependencies are distinct from the installed runtime lock.
    # Resolve wheel-only from the public registry and verify every selected
    # artifact against its exact version metadata before the offline stage.
    for kind,requirements in {
        "build":["numpy==2.3.2","packaging","pip","scikit-build>=0.14.0","setuptools==84.2.1","wheel"],
        "baseline":["numpy==2.5.5",NAME+"=="+VERSION],
        "runtime":["numpy==2.5.5"],
    }.items():
        d=ROOT/(kind+"-wheels");d.mkdir()
        run("acquire-"+kind,[sys.executable,"-m","pip","--isolated","download","--index-url","https://pypi.org/simple","--only-binary=:all:","--dest",str(d),*requirements],timeout=600)
        manifest=wheel_manifest(d)
        (OUT/(kind+"-wheel-manifest.json")).write_text(json.dumps(manifest,indent=2))
def install_env(kind):
    d=ROOT/(kind+"-wheels")
    rows=json.loads((OUT/(kind+"-wheel-manifest.json")).read_text())
    req=ROOT/(kind+"-requirements.txt")
    lines=[]
    for row in rows:
        path=d/row["file"]
        require(path.parent==d and path.is_file() and not path.is_symlink() and sha(path)==row["sha256"],"Wheel hash changed")
        lines.append(path.as_uri()+" --hash=sha256:"+row["sha256"])
    req.write_text("\n".join(lines)+"\n")
    env=ROOT/(kind+"-env")
    run("venv-"+kind,[sys.executable,"-m","venv",str(env)])
    py=env/"bin/python"
    run("install-"+kind,[str(py),"-m","pip","--isolated","install","--no-index","--no-deps","--require-hashes","-r",str(req)])
    run("check-"+kind,[str(py),"-m","pip","check"])
    return py
def probe(py,label):
    code=r'''
import cv2,json,numpy as np,pathlib,sys
root=pathlib.Path(sys.argv[1]);root.mkdir()
img=np.zeros((48,64,3),dtype=np.uint8);img[8:24,10:30]=(70,120,200)
for ext in (".png",".jpg",".webp",".tiff"):
    ok,buf=cv2.imencode(ext,img);assert ok
    decoded=cv2.imdecode(buf,cv2.IMREAD_COLOR);assert decoded.shape==img.shape
video=root/"fixture.avi"
writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*"MJPG"),5.0,(64,48));assert writer.isOpened()
for i in range(10):writer.write(img)
writer.release()
cap=cv2.VideoCapture(str(video));assert cap.isOpened()
frames=0
while True:
    ok,data=cap.read()
    if not ok:break
    assert data.shape==img.shape;frames+=1
cap.release();assert frames==10
info=cv2.getBuildInformation()
assert any("FFMPEG:" in line and "YES" in line for line in info.splitlines())
mods=next((line.split(":",1)[1].split() for line in info.splitlines() if "To be built:" in line),[])
assert mods
pathlib.Path(sys.argv[2]).write_text(info)
print(json.dumps({"version":cv2.__version__,"modules":mods,"frames":frames,"image_formats":["png","jpg","webp","tiff"],"cv2_root":str(pathlib.Path(cv2.__file__).parent)}))
'''
    result=run("probe-"+label,[str(py),"-c",code,str(ROOT/(label+"-probe")),str(OUT/(label+"-build-info.txt"))])
    return json.loads(result.splitlines()[-1])
def build():
    baseline=install_env("baseline");before=probe(baseline,"baseline")
    build_py=install_env("build")
    runtime_py=install_env("runtime")
    source=json.loads((OUT/"source.json").read_text());path=ROOT/"source"/source["file"]
    require(path.parent==ROOT/"source" and sha(path)==source["sha256"],"OpenCV source changed")
    wheel_dir=ROOT/"opencv-built";wheel_dir.mkdir()
    env=dict(os.environ,HOME=str(ROOT),ENABLE_HEADLESS="1",ENABLE_CONTRIB="0",CI_BUILD="0",CMAKE_BUILD_PARALLEL_LEVEL="4",PIP_NO_INDEX="1",PIP_DISABLE_PIP_VERSION_CHECK="1",CMAKE_ARGS="-DWITH_FFMPEG=ON -DOPENCV_FFMPEG_SKIP_BUILD_CHECK=OFF -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF")
    run("build-opencv",[str(build_py),"-m","pip","--isolated","wheel","--no-index","--no-deps","--no-build-isolation","--wheel-dir",str(wheel_dir),str(path)],env=env,timeout=4500)
    wheels=list(wheel_dir.glob("*.whl"));require(len(wheels)==1,"Expected one OpenCV wheel")
    wheel=wheels[0];name,version,_,tags=parse_wheel_filename(wheel.name)
    require(name==NAME and version==Version(VERSION) and tags.intersection(set(sys_tags())),"Built wheel identity mismatch")
    with zipfile.ZipFile(wheel) as z:
        require(z.testzip() is None and not any("/libav" in n or "/libswresample" in n or "/libswscale" in n for n in z.namelist()),"Wheel still bundles FFmpeg")
    run("install-opencv",[str(runtime_py),"-m","pip","--isolated","install","--no-index","--no-deps",str(wheel)])
    run("pip-check-final",[str(runtime_py),"-m","pip","check"])
    after=probe(runtime_py,"candidate")
    require(set(before["modules"]).issubset(set(after["modules"])),"OpenCV module regression")
    extensions=list(pathlib.Path(after["cv2_root"]).glob("*.so"))
    require(len(extensions)==1,"Native OpenCV extension missing or ambiguous")
    linkage=run("native-linkage",["ldd",str(extensions[0])])
    require("not found" not in linkage and all(x in linkage for x in ("libavcodec.so","libavformat.so","libavutil.so","libswscale.so")),"System FFmpeg linkage not established")
    require(not any("opencv_python_headless.libs/libav" in x for x in linkage.splitlines()),"Bundled FFmpeg linkage remains")
    (OUT/"native-linkage.txt").write_text(linkage)
    report={"classification":"SCOPED_OPENCV_SYSTEM_FFMPEG_WHEEL","name":NAME,"version":VERSION,"wheel":wheel.name,"wheel_sha256":sha(wheel),"module_parity":"PASS","system_ffmpeg_linkage":"PASS","video_frames":after["frames"],"image_formats":after["image_formats"],"full_candidate_scan":"NOT_RUN","release_authorized":False}
    (OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    # Only the successfully verified public OpenCV wheel and bounded metadata.
    # The source/build environment is deliberately not transferred.
    transfer=ROOT/"opencv-qualified-transfer";transfer.mkdir()
    with zipfile.ZipFile(wheel) as archive:
        licenses=[n for n in archive.namelist() if ".dist-info/" in n and "license" in n.lower()]
        require(bool(licenses),"Wheel license material absent; transfer denied")
    shutil.copyfile(wheel,transfer/wheel.name)
    require(sha(transfer/wheel.name)==report["wheel_sha256"],"Transfer wheel hash mismatch")
    shutil.copyfile(OUT/"report.json",transfer/"report.json")
    (transfer/"SHA256SUMS").write_text("".join(sha(p)+"  "+p.name+"\n" for p in sorted(transfer.iterdir())))
    print(json.dumps(report))
if __name__=="__main__":
    require(os.getuid()!=0,"Non-root build required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Invalid stage")
