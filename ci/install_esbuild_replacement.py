"""Install the genuine compatibility-tested esbuild binary into exact legacy package."""
import hashlib,json,os,pathlib,re,shutil,sys,tempfile
def require(v,m):
    if not v:raise ValueError(m)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def check_transfer(root):
    expected={"esbuild","LICENSE.md","go-build-info.txt","go-release-sha256.txt","source-commit.txt","report.json"}
    seen=set()
    for line in (root/"SHA256SUMS").read_text().splitlines():
        m=re.fullmatch(r"([a-f0-9]{64})  (.+)",line)
        require(m and m[2] in expected and m[2] not in seen,"Malformed transfer manifest")
        p=root/m[2]
        require(p.is_file() and not p.is_symlink() and sha(p)==m[1],"Transfer hash mismatch")
        seen.add(m[2])
    require(seen==expected and {p.name for p in root.iterdir()}==expected|{"SHA256SUMS"},"Unexpected transfer contents")
    report=json.loads((root/"report.json").read_text())
    require(report=={"classification":"SCOPED_ESBUILD_FIXED_GO_REBUILD","esbuild":"0.14.54","go":"1.27.5","locked_wrapper_api_parity":"PASS","full_desk_rebuild":"NOT_RUN","full_candidate_scan":"NOT_RUN","release_authorized":False},"Unqualified transfer")
    require((root/"source-commit.txt").read_text().strip()=="04ef75fd7ff534a636962f14e11d224c84aa2020","Wrong source")
    require("go1.27.5" in (root/"go-build-info.txt").read_text(),"Wrong Go toolchain")
    require((root/"esbuild").open("rb").read(4)==b"\x7fELF","Native binary required")
    return sha(root/"esbuild")
def main():
    root,bench,out=map(pathlib.Path,sys.argv[1:])
    require(os.getuid()!=0 and bench.resolve()==pathlib.Path("/work/bench") and root.resolve()==pathlib.Path("/work/qualified-esbuild-transfer"),"Exact restricted build scope required")
    replacement=check_transfer(root)
    app=bench/"apps"
    require(app.is_dir(),"Missing application tree")
    targets=[];wrappers=[];previous=set()
    for parent,dirs,files in os.walk(app,followlinks=False):
        p=pathlib.Path(parent)
        if p.name not in {"esbuild","esbuild-linux-64"} or "node_modules" not in p.parts or "package.json" not in files:continue
        m=json.loads((p/"package.json").read_text())
        if m.get("version")!="0.14.54" or m.get("name")!=p.name:continue
        if p.name=="esbuild-linux-64":
            f=p/"bin/esbuild";require(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(app.resolve()),"Invalid legacy native path")
            require(f.open("rb").read(4)==b"\x7fELF","Legacy ELF required")
            previous.add(sha(f));targets.append(f)
        else:wrappers.append(p)
    require(targets and len(previous)==1 and wrappers,"Unexpected legacy binary inventory")
    old=next(iter(previous));require(old!=replacement,"Expected genuine binary replacement")
    for p in wrappers:
        for f in [p/"bin/esbuild",*(p/"lib").glob("downloaded-*")]:
            if not f.is_file() or f.is_symlink():continue
            if f.open("rb").read(4)==b"\x7fELF":
                require(f.resolve().is_relative_to(app.resolve()) and sha(f)==old,"Unrecognized native wrapper copy")
                targets.append(f)
    rows=[]
    for f in sorted(set(targets)):
        with tempfile.NamedTemporaryFile(dir=f.parent,delete=False) as dest:
            temp=pathlib.Path(dest.name)
            try:
                with (root/"esbuild").open("rb") as source:shutil.copyfileobj(source,dest)
                dest.flush();os.fsync(dest.fileno());os.fchmod(dest.fileno(),0o755)
                require(sha(temp)==replacement,"Replacement bytes changed")
                os.replace(temp,f)
            finally:temp.unlink(missing_ok=True)
        require(sha(f)==replacement,"Installed native binary differs")
        rows.append(f.relative_to(bench).as_posix())
    # Version identity is unchanged because the source is unchanged, not because
    # a vulnerable binary or its metadata was disguised.
    report={"classification":"SCOPED_INSTALLED_ESBUILD_FIXED_GO_REPLACEMENT","source":"0.14.54","go":"1.27.5","previous_binary_sha256":old,"replacement_sha256":replacement,"installed_paths":rows,"release_authorized":False}
    out.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
if __name__=="__main__":main()
