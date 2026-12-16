"""Acquire an exact, compatible npm distribution with patched bundled Tar.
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
def inspect(raw,expected):
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as t:
        members=t.getmembers()
        need(len(members)<100000,"Archive member bound")
        names=set()
        for m in members:
            p=pathlib.PurePosixPath(m.name)
            need(not p.is_absolute() and ".." not in p.parts and p.parts[0]=="package" and (m.isfile() or m.isdir()) and m.name not in names,"Unexpected package archive member")
            names.add(m.name)
        pkg=manifest(t.extractfile("package/package.json").read(),"npm",expected)
        found=[]
        for m in members:
            if m.isfile() and m.name.endswith("/node_modules/tar/package.json"):
                v=json.loads(t.extractfile(m).read())
                need(v["name"]=="tar","Bundled Tar identity")
                found.append({"path":m.name,"version":v["version"]})
        need(any(row["path"]=="package/node_modules/tar/package.json" for row in found),"Missing bundled Tar")
        return pkg,found
def compatible(engine):
    if not isinstance(engine,str):return False
    p=subprocess.run(["/opt/node/bin/node","-e","const s=require('/opt/node/lib/node_modules/npm/node_modules/semver');process.exit(s.satisfies(process.version,process.argv[1])?0:1)",engine],check=False)
    return p.returncode==0
def main():
    OUT.mkdir(exist_ok=True)
    current=json.loads((ROOT/"package.json").read_text())
    old=json.loads((ROOT/"node_modules/tar/package.json").read_text())
    need(current["name"]=="npm" and old["name"]=="tar" and old["version"]=="7.5.22","Unexpected baseline; reconcile first")
    need(not fixed(old["version"]),"Red control did not reproduce outdated Tar")
    print(json.dumps({"classification":"TAR_VERSION_RED_CONTROL","baseline_npm":current["version"],"baseline_tar":old["version"],"fixed_version_gate":"FAIL_AS_EXPECTED"}),flush=True)
    baseline=version(current["version"]);need(baseline,"Unsupported npm baseline")
    listing=json.loads(read(REG+"/npm",32*1024*1024,"application/vnd.npm.install-v1+json"))
    candidates=sorted(((version(v),v) for v in listing["versions"] if version(v) and version(v)[0]==baseline[0] and version(v)>=baseline),reverse=True)[:12]
    attempted=[]
    for _,v in candidates:
        meta=json.loads(read(REG+"/npm/"+v,8*1024*1024))
        need(meta["name"]=="npm" and meta["version"]==v,"Registry identity")
        if meta.get("deprecated") or not compatible(meta.get("engines",{}).get("node")):continue
        raw=archive(meta)
        pkg,found=inspect(raw,v)
        need(pkg.get("engines",{})==meta.get("engines",{}),"Engine metadata mismatch")
        attempted.append({"npm":v,"tar":found})
        if not all(fixed(row["version"]) for row in found):continue
        (OUT/"npm-qualified.tgz").write_bytes(raw)
        report={"classification":"SCOPED_NPM_TAR_CANDIDATE_INPUT","source_scan_run":49868286962,"source_owner_review_run":49879887358,"source_artifact":17035574277,"baseline_npm":current["version"],"baseline_tar":old["version"],"candidate_npm":v,"candidate_tar":found,"npm_node_engine":pkg["engines"]["node"],"archive_sha256":hashlib.sha256(raw).hexdigest(),"archive_integrity":meta["dist"]["integrity"],"archive_url":meta["dist"]["tarball"],"attempted":attempted,"release_authorized":False}
        (OUT/"input.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report),flush=True);return
    (OUT/"candidate-rejections.json").write_text(json.dumps(attempted,indent=2)+"\n")
    raise ValueError("No compatible complete npm release with fixed bundled Tar found")
if __name__=="__main__":main()
