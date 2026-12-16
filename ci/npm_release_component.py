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
    # Evaluate actual publisher version metadata. Do not force an unsupported
    # tar major into npm or assume the latest dist-tag is a compatible fix.
    req=urllib.request.Request("https://registry.npmjs.org/npm",headers={"Accept":"application/vnd.npm.install-v1+json"})
    with urllib.request.urlopen(req,timeout=90) as response:
        require(response.geturl()==req.full_url,"Unexpected registry redirect")
        packed=response.read(64*1024*1024+1)
    require(0<len(packed)<=64*1024*1024,"Registry version metadata exceeds limit")
    registry=json.loads(packed)
    require(registry["name"]=="npm" and isinstance(registry.get("versions"),dict),"Unexpected registry packument")
    node=str(ROOT/"node/bin/node")
    semver=str(NPM/"node_modules/semver")
    candidates=[]
    for version,m in registry["versions"].items():
        if not isinstance(version,str) or not version.startswith(("11.","12.")) or m.get("deprecated"):continue
        engine=m.get("engines",{}).get("node");tar=m.get("dependencies",{}).get("tar")
        if isinstance(engine,str) and isinstance(tar,str):
            candidates.append({"version":version,"node":engine,"tar":tar})
    candidate_file=ROOT/"registry-candidates.json"
    candidate_file.write_text(json.dumps(candidates))
    js="""const fs=require('node:fs'),s=require(process.argv[1]);
const rows=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const current=process.argv[3],node=process.version;
const compatible=rows.filter(x=>s.valid(x.version)&&s.gte(x.version,current)&&!s.prerelease(x.version)&&s.validRange(x.node)&&s.satisfies(node,x.node));
compatible.sort((a,b)=>s.rcompare(a.version,b.version));
const fixes=compatible.filter(x=>s.validRange(x.tar)&&s.satisfies('8.0.2',x.tar));
console.log(JSON.stringify({compatible:compatible.slice(0,20),eligible:fixes}));"""
    result=json.loads(run([node,"-e",js,semver,str(candidate_file),original["version"]]))
    record={"classification":"OFFICIAL_NPM_RELEASE_CANDIDATE","original_npm":original["version"],"original_tar":old["version"],"registry_dist_tags":registry.get("dist-tags",{}),"compatible_release_sample":result["compatible"],"eligible_release_count":len(result["eligible"]),"eligible_releases":result["eligible"],"required_tar_range":"accepts 8.0.2","release_authorized":False}
    (OUT/"candidate.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(record),flush=True)
    require(result["eligible"],"No compatible official npm release declares the required fixed tar major")
    version=result["eligible"][0]["version"]
    current=registry["versions"][version]
    m=json.loads(get("https://registry.npmjs.org/npm/"+version,8*1024*1024))
    require(m["name"]=="npm" and m["version"]==version and m["dist"]["integrity"]==current["dist"]["integrity"] and m["dependencies"]["tar"]==current["dependencies"]["tar"],"Registry version identity changed")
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
    run([node,"-e","const s=require(process.argv[1]);if(!s.gte(process.argv[2],'8.0.2')||!s.satisfies(process.argv[2],process.argv[3]))process.exit(1);",semver,target["version"],installed["dependencies"]["tar"]])
    shutil.rmtree(NPM);shutil.move(str(new),str(NPM))
    record.update(npm=version,tar=target["version"],archive_sha256=hashlib.sha256(raw).hexdigest(),archive_integrity=d["integrity"],classification="SCOPED_OFFICIAL_NPM_RELEASE_REPLACEMENT")
    (OUT/"replacement.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(record),flush=True)
if __name__=="__main__":main()
