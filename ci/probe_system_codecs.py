"""Actual native wheel verification. Only isolated qualification environments."""
import hashlib,importlib.metadata,json,os,pathlib,re,subprocess,sys,zipfile
from codec_contract import CODEC,verify
assert os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863"
out=pathlib.Path("opencv-codec-evidence");out.mkdir(exist_ok=True)
root=pathlib.Path(sys.prefix)
record=json.loads(pathlib.Path("opencv-source-evidence/report.json").read_text())["results"]
assert len(record)==1 and record[0]["status"]=="SOURCE_WHEEL_BUILT"
wheel=pathlib.Path("opencv-source-evidence")/record[0]["wheel"]
with wheel.open("rb") as stream:assert hashlib.file_digest(stream,"sha256").hexdigest()==record[0]["wheel_sha256"]
with zipfile.ZipFile(wheel) as archive:
    bundled=[p for p in archive.namelist() if CODEC.fullmatch(pathlib.PurePosixPath(p).name)]
if bundled:raise ValueError("Wheel contains bundled codec libraries")
import cv2,numpy as np
assert importlib.metadata.version("opencv-python-headless")=="5.1.0.95"
assert pathlib.Path(cv2.__file__).resolve().is_relative_to(root.resolve())
paths=list(pathlib.Path(cv2.__file__).parent.glob("cv2*.so"))
assert len(paths)==1
linked=subprocess.check_output(["ldd",str(paths[0])],text=True)
(out/"opencv-linkage.txt").write_text(linked)
if "not found" in linked:raise ValueError("Missing native shared object")
links={};owners={}
for line in linked.splitlines():
    m=re.match(r"\s*(\S+)\s+=>\s+(/\S+)\s+\(",line)
    if not m or not CODEC.fullmatch(m.group(1)):continue
    name,raw=m.groups();resolved=str(pathlib.Path(raw).resolve())
    links[name]=resolved
    # dpkg may register the linker path or its canonical /usr path.
    owner=None
    for candidate in dict.fromkeys((resolved,raw)):
        r=subprocess.run(["dpkg-query","-S",candidate],capture_output=True,text=True)
        if r.returncode==0:
            matches=[l.split(": ",1)[0] for l in r.stdout.splitlines() if ": " in l]
            if len(matches)==1:owner=matches[0];break
    if owner:
        status=subprocess.check_output(["dpkg-query","-W","-f=${db:Status-Status}",owner],text=True)
        if status=="installed":owners[resolved]=owner
verified=verify(links,owners,[str(x.relative_to(root)) for x in root.rglob("*") if x.is_file() and CODEC.fullmatch(x.name)])
video=out/"test.mp4"
subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc=size=64x48:rate=5:duration=2","-threads","1","-pix_fmt","yuv420p","-c:v","mpeg4","-q:v","5",str(video)],check=True)
image=np.arange(64*48*3,dtype=np.uint8).reshape(48,64,3)
ok,buf=cv2.imencode(".png",image);assert ok and np.array_equal(image,cv2.imdecode(buf,cv2.IMREAD_COLOR))
cap=cv2.VideoCapture(str(video),cv2.CAP_FFMPEG)
assert cap.isOpened() and cap.getBackendName()=="FFMPEG"
frames=0
while True:
    ok,frame=cap.read()
    if not ok:break
    assert frame.shape==(48,64,3)
    frames+=1;assert frames<=10
cap.release();assert frames==10
(out/"build-information.txt").write_text(cv2.getBuildInformation())
report={"classification":"EXACT_OPENCV_SYSTEM_CODEC_CANDIDATE","opencv":cv2.__version__,"package_version":importlib.metadata.version("opencv-python-headless"),"codec_links":{k:links[k] for k in verified},"package_owners":owners,"bundled_codec_libraries":0,"png_roundtrip":"PASS","ffmpeg_video_frames":frames,"independent_scanners":"NOT_RUN","native_site":"NOT_RUN","release_authorized":False}
(out/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
