"""Validate a locally rebuilt Restic package bound to the exact qualification run."""
import hashlib,json,pathlib,re,subprocess,sys,tarfile,io
root=pathlib.Path(sys.argv[1]).resolve()
pkg=root/"restic_0.20.0+lifeline2_amd64.deb"
def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bound(name,expected):
    p=root/name;require(p.is_file() and not p.is_symlink(), "Missing package evidence")
    match=re.fullmatch(r"([a-f0-9]{64})  "+re.escape(expected)+r"\n?",p.read_text())
    require(match is not None,"Unexpected hash manifest")
    return match[1]
require(pkg.is_file() and not pkg.is_symlink() and digest(pkg)==bound("SHA256SUMS",pkg.name),"Restic package SHA256 mismatch")
report=json.loads((root/"report.json").read_text())
require(report.get("classification")=="SCOPED_RESTIC_PATCHED_GO_XNET_REBUILD" and report.get("go")=="1.27.5" and report.get("x_net")=="v0.64.0" and report.get("restic")=="0.20.0" and report.get("previous_repository_restore")=="PASS" and report.get("new_backup_previous_reader")=="PASS" and report.get("release_authorized") is False,"Restic scope mismatch")
require((root/"source-commit.txt").read_text().strip()=="9c88ff768f10c192dc6a87619a65a16374080e33","Wrong upstream source")
for field,value in {"Package":"restic","Version":"0.20.0+lifeline2","Architecture":"amd64"}.items():
    require(subprocess.check_output(["dpkg-deb","-f",str(pkg),field],text=True).strip()==value,"Unexpected Debian identity")
data=subprocess.check_output(["dpkg-deb","--fsys-tarfile",str(pkg)])
with tarfile.open(fileobj=io.BytesIO(data),mode="r:") as t:
    binary=None
    for member in t:
        path=pathlib.PurePosixPath(member.name)
        require(not path.is_absolute() and ".." not in path.parts and (path==pathlib.PurePosixPath(".") or path.parts[0]=="usr"),"Unexpected package path")
        require(member.isdir() or member.isfile(),"Unexpected package special file")
        require(member.uid==0 and member.gid==0,"Unexpected package ownership")
        if member.isdir():require(member.mode==0o755,"Unsafe directory mode")
        elif path==pathlib.PurePosixPath("usr/bin/restic"):
            require(member.mode==0o755 and binary is None,"Invalid Restic executable")
            binary=hashlib.file_digest(t.extractfile(member),"sha256").hexdigest()
        else:require(member.mode==0o644 and path.parts[:2]==("usr","share"),"Unexpected package file mode or location")
    require(binary==bound("restic-binary.sha256","restic"),"Packaged binary differs from compatibility-tested binary")
# Static build metadata of actual package executable; do not execute it here.
import tempfile
with tempfile.TemporaryDirectory() as scratch:
    subprocess.run(["dpkg-deb","--extract",str(pkg),scratch],check=True)
    info=subprocess.check_output(["go","version","-m",str(pathlib.Path(scratch)/"usr/bin/restic")],text=True)
    require(re.search(r"(?m)^[^\n]+:\s+go1\.27\.5$",info) is not None and re.search(r"(?m)^\s*dep\s+golang\.org/x/net\s+v0\.64\.0(?:\s|$)",info) is not None,"Actual Restic binary dependency metadata mismatch")
print(json.dumps({"classification":"SCOPED_VERIFIED_RESTIC_XNET_PACKAGE_TRANSFER","package_sha256":digest(pkg),"binary_sha256":binary,"x_net":"v0.64.0","release_authorized":False}))
