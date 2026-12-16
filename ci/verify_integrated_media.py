"""Repeat synthetic media compatibility on the exact scanned runtime."""
import hashlib,importlib.metadata,json,os,pathlib,subprocess,sys,tempfile
import importlib.util
import re
def require(ok,msg):
    if not ok:raise ValueError(msg)
expected=json.loads(pathlib.Path(sys.argv[1]).read_text())
require(os.getuid()!=0 and expected["classification"]=="SCOPED_VERIFIED_OPENCV_WHEEL_TRANSFER","Restricted runtime required")
require(importlib.metadata.version("opencv-python-headless")==expected["version"],"Distribution version mismatch")
spec=importlib.util.find_spec("cv2")
require(spec is not None and spec.origin,"Native module missing")
root=pathlib.Path(spec.origin).parent
ext=list(root.glob("*.so"));require(len(ext)==1,"Native extension mismatch")
with ext[0].open("rb") as f:require(hashlib.file_digest(f,"sha256").hexdigest()==expected["native_extension_sha256"],"Installed extension bytes differ")
linkage=subprocess.check_output(["ldd",str(ext[0])],text=True)
missing=sorted({m.group(1) for line in linkage.splitlines() if (m:=re.fullmatch(r"\s*([A-Za-z0-9_.+-]+)\s+=>\s+not found\s*",line))})
if missing:
    print(json.dumps({"classification":"INTEGRATED_MEDIA_LINKAGE_FAILURE","missing_sonames":missing,"release_authorized":False}),flush=True)
require("not found" not in linkage and all(x in linkage for x in ("libavcodec.so","libavformat.so","libavutil.so","libswscale.so")),"System FFmpeg linkage missing")
require(not any("opencv_python_headless.libs/libav" in line for line in linkage.splitlines()),"Bundled FFmpeg still linked")
import cv2,numpy as np
require(pathlib.Path(cv2.__file__).parent==root,"Imported module differs from inspected extension")
image=np.zeros((48,64,3),dtype=np.uint8)
image[8:24,10:30]=(70,120,200)
for suffix in (".png",".jpg",".webp",".tiff"):
    ok,buf=cv2.imencode(suffix,image)
    require(ok and cv2.imdecode(buf,cv2.IMREAD_COLOR).shape==image.shape,"Image format regression")
with tempfile.TemporaryDirectory(prefix="lifeline-media-") as d:
    video=str(pathlib.Path(d)/"fixture.avi")
    writer=cv2.VideoWriter(video,cv2.VideoWriter_fourcc(*"MJPG"),5.0,(64,48))
    require(writer.isOpened(),"Video writer unavailable")
    for _ in range(10):writer.write(image)
    writer.release()
    reader=cv2.VideoCapture(video);require(reader.isOpened(),"Video reader unavailable")
    frames=0
    while True:
        ok,frame=reader.read()
        if not ok:break
        require(frame.shape==image.shape,"Frame shape mismatch")
        frames+=1
    reader.release();require(frames==10,"Frame count mismatch")
print(json.dumps({"classification":"SCOPED_INTEGRATED_RUNTIME_MEDIA","exact_extension":"PASS","system_ffmpeg_linkage":"PASS","image_formats":4,"video_frames":10,"release_authorized":False}))
