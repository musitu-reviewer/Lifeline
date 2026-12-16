"""Genuine compatible npm-bundled tar replacement in a disposable toolchain."""
import base64,hashlib,json,os,pathlib,shutil,sys,tarfile,urllib.request
ROOT=pathlib.Path("/work")
NPM=ROOT/"node/lib/node_modules/npm"
OLD=NPM/"node_modules/tar"
OUT=ROOT/"npm-tar-evidence"
VERSION="7.5.24"
def require(v,m):
    if not v:raise ValueError(m)
def get(url,limit):
    with urllib.request.urlopen(url,timeout=60) as r:
        require(r.geturl()==url,"Unexpected registry redirect")
        data=r.read(limit+1)
    require(0<len(data)<=limit,"Registry object exceeds bounded size")
    return data
def main():
    require(os.getuid()!=0 and os.getgid()!=0 and sys.argv[1:]==["prepare"],"Restricted trial required")
    OUT.mkdir()
    shutil.copytree("/opt/node",ROOT/"node",symlinks=True)
    npm=json.loads((NPM/"package.json").read_text())
    old=json.loads((OLD/"package.json").read_text())
    require(npm["name"]=="npm" and npm["version"]=="11.21.3" and npm["dependencies"]["tar"]=="^7.5.22" and old["name"]=="tar" and old["version"]=="7.5.22","Unexpected bundled dependency identity")
    m=json.loads(get("https://registry.npmjs.org/tar/"+VERSION,4*1024*1024))
    require(m["name"]=="tar" and m["version"]==VERSION and not m.get("deprecated"),"Unexpected target identity")
    d=m["dist"];url="https://registry.npmjs.org/tar/-/tar-"+VERSION+".tgz"
    require(d["tarball"]==url,"Unexpected archive origin")
    raw=get(url,16*1024*1024)
    require(d["integrity"]=="sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode() and d["shasum"]==hashlib.sha1(raw).hexdigest(),"Archive integrity mismatch")
    transfer=ROOT/"npm-tar-transfer";transfer.mkdir()
    archive=transfer/("tar-"+VERSION+".tgz");archive.write_bytes(raw)
    scratch=ROOT/"tar-new";scratch.mkdir()
    with tarfile.open(archive) as t:
        require(all(pathlib.PurePosixPath(x.name).parts[0]=="package" and not x.issym() and not x.islnk() for x in t.getmembers()),"Unexpected target archive member")
        t.extractall(scratch,filter="data")
    new=json.loads((scratch/"package/package.json").read_text())
    require(new["name"]=="tar" and new["version"]==VERSION and new.get("dependencies")==old.get("dependencies") and new.get("optionalDependencies",{})==old.get("optionalDependencies",{}) and new.get("engines")==old.get("engines"),"Dependency contract changed")
    # Fail rather than leaving contradictory shipped lockfile metadata.
    for file in (NPM/"package-lock.json",NPM/"npm-shrinkwrap.json",NPM/"node_modules/.package-lock.json"):
        if file.exists():
            data=json.loads(file.read_text())
            require(not any(k.endswith("/node_modules/tar") or k=="node_modules/tar" for k in data.get("packages",{})) and "tar" not in data.get("dependencies",{}),"Bundled lock also requires a genuine resolver update")
    require(OLD.is_dir() and not OLD.is_symlink(),"Unexpected bundled tar path")
    shutil.rmtree(OLD);shutil.move(str(scratch/"package"),str(OLD))
    report={"classification":"SCOPED_NPM_TAR_GENUINE_DEPENDENCY_REPLACEMENT","npm":npm["version"],"previous_tar":old["version"],"tar":new["version"],"declared_dependencies_unchanged":True,"archive_sha256":hashlib.sha256(raw).hexdigest(),"archive_integrity":d["integrity"],"release_authorized":False}
    (OUT/"replacement.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
if __name__=="__main__":main()
