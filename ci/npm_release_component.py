"""Evaluate a complete publisher npm release rather than forcing tar outside npm's range."""
import base64,hashlib,json,os,pathlib,shutil,subprocess,sys,tarfile,urllib.request
ROOT=pathlib.Path("/work")
OUT=ROOT/"npm-tar-evidence"
NPM=ROOT/"node/lib/node_modules/npm"
def require(ok,msg):
    if not ok:raise ValueError(msg)
def get(url,limit):
    with urllib.request.urlopen(url,timeout=60) as response:
        require(response.geturl()==url,"Unexpected registry redirect")
        raw=response.read(limit+1)
    require(0<len(raw)<=limit,"Registry response outside limit")
    return raw
def read(p):return json.loads(p.read_text())
def run(args):
    p=subprocess.run(args,capture_output=True,text=True,check=True,timeout=30)
    return p.stdout.strip()
def main():
    require(os.getuid()!=0 and os.getgid()!=0 and sys.argv[1:]==["prepare"],"Non-root exact acquisition stage required")
    OUT.mkdir()
    shutil.copytree("/opt/node",ROOT/"node",symlinks=True)
    original=read(NPM/"package.json")
    old=read(NPM/"node_modules/tar/package.json")
    require(original["name"]=="npm" and original["version"]=="11.21.3" and old["name"]=="tar" and old["version"]=="7.5.22","Unexpected publisher baseline")
    current=json.loads(get("https://registry.npmjs.org/npm/latest",8*1024*1024))
    version=current["version"]
    require(isinstance(version,str) and current["name"]=="npm" and not current.get("deprecated"),"No supported publisher release")
    node=str(ROOT/"node/bin/node")
    semver=str(NPM/"node_modules/semver")
    test="const s=require(process.argv[1]);if(!s.valid(process.argv[2])||!s.gt(process.argv[2],process.argv[3])||s.major(process.argv[2])!==s.major(process.argv[3])||!s.satisfies(process.version,process.argv[4]))process.exit(1);"
    record={"classification":"OFFICIAL_NPM_RELEASE_CANDIDATE","original_npm":original["version"],"original_tar":old["version"],"registry_latest_npm":version,"registry_declared_tar":current.get("dependencies",{}).get("tar"),"node_engine":current.get("engines",{}).get("node"),"release_authorized":False}
    (OUT/"candidate.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(record),flush=True)
    run([node,"-e",test,semver,version,original["version"],current["engines"]["node"]])
    m=json.loads(get("https://registry.npmjs.org/npm/"+version,8*1024*1024))
    require(m["name"]=="npm" and m["version"]==version and m["dist"]==current["dist"],"Registry version identity changed")
    d=m["dist"];url="https://registry.npmjs.org/npm/-/npm-"+version+".tgz"
    require(d["tarball"]==url,"Unexpected archive origin")
    raw=get(url,64*1024*1024)
    require(d["integrity"]=="sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode() and d["shasum"]==hashlib.sha1(raw).hexdigest(),"Publisher archive integrity mismatch")
    transfer=ROOT/"npm-tar-transfer";transfer.mkdir()
    archive=transfer/("npm-"+version+".tgz");archive.write_bytes(raw)
    scratch=ROOT/"npm-new";scratch.mkdir()
    with tarfile.open(archive) as tar:
        require(all(x.name and pathlib.PurePosixPath(x.name).parts[0]=="package" and (x.isfile() or x.isdir()) for x in tar.getmembers()),"Unexpected archive member")
        tar.extractall(scratch,filter="data")
    new=scratch/"package"
    installed=read(new/"package.json");target=read(new/"node_modules/tar/package.json")
    require(installed["name"]=="npm" and installed["version"]==version and installed["dependencies"]["tar"]==m["dependencies"]["tar"],"Publisher manifest mismatch")
    require(target["name"]=="tar","Bundled tar package not present")
    run([node,"-e","const s=require(process.argv[1]);if(!s.gt(process.argv[2],'7.5.24')||!s.satisfies(process.argv[2],process.argv[3]))process.exit(1);",semver,target["version"],installed["dependencies"]["tar"]])
    shutil.rmtree(NPM);shutil.move(str(new),str(NPM))
    record.update(npm=version,tar=target["version"],archive_sha256=hashlib.sha256(raw).hexdigest(),archive_integrity=d["integrity"],classification="SCOPED_OFFICIAL_NPM_RELEASE_REPLACEMENT")
    (OUT/"replacement.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(record),flush=True)
if __name__=="__main__":main()
