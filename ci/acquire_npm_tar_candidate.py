"""Acquire exact patched Tar within the original npm consumer and dependency ranges.
Run only against the public Node toolchain in isolated qualification.
"""
import base64,hashlib,io,json,pathlib,re,subprocess,sys,tarfile,urllib.parse,urllib.request
ROOT=pathlib.Path("/opt/node/lib/node_modules/npm")
OUT=pathlib.Path(sys.argv[1])
REG="https://registry.npmjs.org"
FLOOR=(7,5,24)
def need(value,message):
    if not value: raise ValueError(message)
def read(url,limit,accept="application/json"):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"Accept":accept}),timeout=90) as response:
        need(response.geturl()==url,"Unexpected registry redirect")
        data=response.read(limit+1)
    need(0<len(data)<=limit,"Registry input size")
    return data
def version(value):
    m=re.fullmatch(r"(\d+)\.(\d+)\.(\d+)",value)
    return tuple(map(int,m.groups())) if m else None
def fixed(v):
    t=version(v)
    return t is not None and (FLOOR<=t<(8,0,0) or (8,0,2)<=t<(9,0,0))
def manifest(data,name,expected):
    item=json.loads(data)
    need(item["name"]==name and item["version"]==expected,"Archive package identity")
    return item
def archive(meta):
    d=meta["dist"];u=urllib.parse.urlsplit(d["tarball"])
    need(u.scheme=="https" and u.netloc=="registry.npmjs.org" and not u.query and not u.fragment,"Unexpected registry archive")
    raw=read(d["tarball"],64*1024*1024,"application/octet-stream")
    need(d["integrity"]=="sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode() and d["shasum"]==hashlib.sha1(raw).hexdigest(),"Registry archive integrity mismatch")
    return raw
def compatible(engine):
    if not isinstance(engine,str):return False
    p=subprocess.run(["/opt/node/bin/node","-e","const s=require('/opt/node/lib/node_modules/npm/node_modules/semver');process.exit(s.satisfies(process.version,process.argv[1])?0:1)",engine],check=False)
    return p.returncode==0
def main():
    OUT.mkdir(exist_ok=True)
    current=json.loads((ROOT/"package.json").read_text())
    old=json.loads((ROOT/"node_modules/tar/package.json").read_text())
    need(current["name"]=="npm" and current["version"]=="11.21.3" and old["name"]=="tar" and old["version"]=="7.5.22","Unexpected baseline; reconcile first")
    edges=json.loads(subprocess.check_output(["/opt/node/bin/node","/probe/edges.cjs"],text=True))
    target="7.5.24"
    top="node_modules/tar/package.json"
    consumers=[row for row in edges if row["resolved"]==top]
    need(consumers and any(row["consumer"]=="." for row in consumers),"Missing npm consumer")
    print(json.dumps({"classification":"TAR_DECLARED_RANGE_INSPECTION","baseline_npm":current["version"],"baseline_tar":old["version"],"target":target,"consumers":consumers}),flush=True)
    def satisfies(v,r):
        return subprocess.run(["/opt/node/bin/node","-e","const s=require('/opt/node/lib/node_modules/npm/node_modules/semver');process.exit(s.validRange(process.argv[2])&&s.satisfies(process.argv[1],process.argv[2])?0:1)",v,r],check=False).returncode==0
    need(not fixed(old["version"]) and fixed(target),"Fixed target control")
    need(all(satisfies(target,row["range"]) for row in consumers),"Target outside an installed consumer's declared range")
    meta=json.loads(read(REG+"/tar/"+target,8*1024*1024))
    need(meta["name"]=="tar" and meta["version"]==target and not meta.get("deprecated"),"Unexpected target registry identity")
    need(compatible(meta.get("engines",{}).get("node")),"Target Node engine incompatible")
    raw=archive(meta)
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as t:
        members=t.getmembers();need(0<len(members)<10000,"Archive member bound")
        names=set()
        for m in members:
            q=pathlib.PurePosixPath(m.name)
            need(not q.is_absolute() and ".." not in q.parts and q.parts[0]=="package" and (m.isfile() or m.isdir()) and m.name not in names,"Unexpected archive member")
            names.add(m.name)
        pkg=manifest(t.extractfile("package/package.json").read(),"tar",target)
    for group in ("dependencies","optionalDependencies","peerDependencies","engines"):
        need(pkg.get(group,{})==meta.get(group,{}),"Target registry manifest mismatch: "+group)
    need(not pkg.get("optionalDependencies") and not pkg.get("peerDependencies"),"Changed optional or peer closure requires review")
    deps=[]
    for name,range_ in sorted(pkg.get("dependencies",{}).items()):
        need(re.fullmatch(r"(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+",name),"Unexpected dependency name")
        # With the target installed at the original location, existing npm
        # sibling packages must meet its exact declared dependency ranges.
        parent=ROOT/"node_modules"/"tar"
        resolved=None
        for base in (parent/"node_modules",ROOT/"node_modules"):
            f=base/name/"package.json"
            if f.is_file():resolved=f;break
        need(resolved and resolved.is_relative_to(ROOT),"Missing existing dependency: "+name)
        item=json.loads(resolved.read_text())
        need(item["name"]==name and satisfies(item["version"],range_),"Existing closure incompatible: "+name)
        # Nested files within the replaced directory would disappear.
        need(not resolved.is_relative_to(parent),"Nested dependency needs separate qualification")
        deps.append({"name":name,"range":range_,"version":item["version"],"path":str(resolved.relative_to(ROOT))})
    (OUT/"tar-qualified.tgz").write_bytes(raw)
    report={"classification":"SCOPED_NPM_TAR_TARGETED_INPUT","source_scan_run":49868286962,"source_owner_review_run":49879887358,"source_artifact":17035574277,"baseline_npm":current["version"],"baseline_tar":old["version"],"candidate_npm":current["version"],"candidate_tar":[{"path":"package/node_modules/tar/package.json","version":target}],"npm_tar_range":current["dependencies"]["tar"],"consumer_edges":edges,"target_dependency_closure":deps,"target_node_engine":pkg["engines"]["node"],"archive_sha256":hashlib.sha256(raw).hexdigest(),"archive_integrity":meta["dist"]["integrity"],"archive_url":meta["dist"]["tarball"],"release_authorized":False}
    (OUT/"input.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report),flush=True)
if __name__=="__main__":main()
