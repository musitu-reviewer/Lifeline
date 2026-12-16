"""Validate the exact, successfully qualified public OpenCV transfer without executing it."""
import hashlib,json,pathlib,re,sys,zipfile
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
root=pathlib.Path(sys.argv[1]).resolve()
report=json.loads((root/"report.json").read_text())
require(report["classification"]=="SCOPED_OPENCV_SYSTEM_FFMPEG_WHEEL" and report["release_authorized"] is False,"Incorrect report scope")
require(report["name"]=="opencv-python-headless" and report["version"]=="5.1.0.95" and report["module_parity"]==report["system_ffmpeg_linkage"]=="PASS","OpenCV qualification incomplete")
require(report["video_frames"]==10 and set(report["image_formats"])=={"png","jpg","webp","tiff"},"Media fixture mismatch")
name=report["wheel"]
require(isinstance(name,str) and re.fullmatch(r"opencv_python_headless-5\.1\.0\.95-cp314-cp314-linux_x86_64\.whl",name),"Unexpected wheel identity")
expected={name,"report.json"}
seen=set()
for line in (root/"SHA256SUMS").read_text().splitlines():
    m=re.fullmatch(r"([0-9a-f]{64})  (.+)",line)
    require(m and m[2] in expected and m[2] not in seen,"Invalid transfer manifest")
    p=root/m[2];require(p.is_file() and not p.is_symlink() and sha(p)==m[1],"Transfer hash mismatch")
    seen.add(m[2])
require(seen==expected and {p.name for p in root.iterdir()}==expected|{"SHA256SUMS"},"Unexpected transfer content")
wheel=root/name
require(sha(wheel)==report["wheel_sha256"],"Qualified wheel differs")
with zipfile.ZipFile(wheel) as z:
    require(z.testzip() is None,"Wheel corrupt")
    members=z.namelist()
    require(len(members)==len(set(members)),"Duplicate wheel members")
    require(all(not pathlib.PurePosixPath(n).is_absolute() and ".." not in pathlib.PurePosixPath(n).parts for n in members),"Unsafe wheel member")
    require(not any("/libav" in n or "/libswresample" in n or "/libswscale" in n for n in members),"Bundled FFmpeg remains")
    extensions=[n for n in members if n.startswith("cv2/") and n.endswith(".so") and "/" not in n.removeprefix("cv2/")]
    require(len(extensions)==1,"Expected one native extension")
    with z.open(extensions[0]) as f:extension_sha=hashlib.file_digest(f,"sha256").hexdigest()
print(json.dumps({"classification":"SCOPED_VERIFIED_OPENCV_WHEEL_TRANSFER","wheel_sha256":sha(wheel),"native_extension_sha256":extension_sha,"version":report["version"],"release_authorized":False}))
