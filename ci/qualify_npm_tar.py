"""Qualify a genuine npm same-range tar dependency upgrade on disposable Node bytes."""
import base64,hashlib,json,os,pathlib,shutil,subprocess,sys,tarfile,urllib.request,urllib.parse
ROOT=pathlib.Path("/work")
OUT=ROOT/"npm-tar-evidence"
VERSION="7.5.24"
ARCHIVE="tar-7.5.24.tgz"
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def acquire():
    with urllib.request.urlopen("https://registry.npmjs.org/tar/"+VERSION,timeout=30) as response:
        raw=response.read(2*1024*1024+1)
    require(len(raw)<=2*1024*1024,"Registry metadata exceeds limit")
    m=json.loads(raw)
    require(m["name"]=="tar" and m["version"]==VERSION,"Unexpected registry package")
    d=m["dist"];url=urllib.parse.urlsplit(d["tarball"])
    require(url.scheme=="https" and url.netloc=="registry.npmjs.org" and url.path=="/tar/-/"+ARCHIVE and not url.query and not url.fragment,"Unexpected tarball URL")
    with urllib.request.urlopen(d["tarball"],timeout=30) as response:
        raw=response.read(16*1024*1024+1)
    require(len(raw)<=16*1024*1024,"Registry archive exceeds limit")
    require(d["integrity"]=="sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode(),"Publisher integrity mismatch")
    p=ROOT/ARCHIVE;p.write_bytes(raw)
    (OUT/"registry.json").write_text(json.dumps({"name":"tar","version":VERSION,"filename":ARCHIVE,"sha256":sha(p),"integrity":d["integrity"]},indent=2))
def run(cmd,cwd,env):
    p=subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,text=True,timeout=90)
    if p.returncode:
        print(p.stderr[-2500:]);raise SystemExit(p.returncode)
    return p.stdout.strip()
def qualify():
    reg=json.loads((OUT/"registry.json").read_text());p=ROOT/ARCHIVE
    require(reg["name"]=="tar" and reg["version"]==VERSION and sha(p)==reg["sha256"],"Tar archive mismatch")
    node=ROOT/"node";shutil.copytree("/opt/node",node,symlinks=True)
    npm=node/"lib/node_modules/npm";old=npm/"node_modules/tar"
    original=json.loads((old/"package.json").read_text())
    require(original["name"]=="tar" and original["version"]=="7.5.22","Unexpected npm tar baseline")
    d=ROOT/"new-tar";d.mkdir()
    with tarfile.open(p) as tar:
        for entry in tar.getmembers():
            rel=pathlib.PurePosixPath(entry.name)
            require(not rel.is_absolute() and ".." not in rel.parts and rel.parts[0]=="package" and (entry.isfile() or entry.isdir()),"Unexpected public archive member")
        tar.extractall(d,filter="data")
    new=d/"package"
    m=json.loads((new/"package.json").read_text())
    require(m["name"]=="tar" and m["version"]==VERSION and m["dependencies"]==original["dependencies"] and m["exports"]==original["exports"],"Same-range dependency or export contract changed")
    e={"HOME":str(ROOT),"PATH":str(node/"bin")+":/usr/bin:/bin","LANG":"C.UTF-8","npm_config_offline":"true","npm_config_ignore_scripts":"true","npm_config_audit":"false","npm_config_fund":"false","npm_config_cache":str(ROOT/"npm-cache")}
    js="const semver=require(process.argv[1]);const p=require(process.argv[2]);if(!semver.satisfies(process.argv[3],p.dependencies.tar))process.exit(1);console.log(p.version)"
    npm_version=run([node/"bin/node","-e",js,npm/"node_modules/semver",npm/"package.json",VERSION],ROOT,e)
    require(npm_version=="11.21.3","Unexpected npm version")
    # Genuine dependency replacement in a disposable derivative. No version
    # relabelling; the complete original package is removed before installing.
    shutil.rmtree(old);shutil.move(new,old)
    fixture=ROOT/"fixture";fixture.mkdir()
    (fixture/"package.json").write_text(json.dumps({"name":"lifeline-synthetic-archive","version":"1.0.0","main":"index.js","files":["index.js"]}))
    (fixture/"index.js").write_text("module.exports = 1500;\n")
    pack=ROOT/"pack";pack.mkdir()
    output=run([node/"bin/node",npm/"bin/npm-cli.js","pack","--offline","--ignore-scripts","--json","--pack-destination",pack],fixture,e)
    doc=json.loads(output);require(len(doc)==1,"Unexpected npm pack result")
    tgz=pack/doc[0]["filename"];require(tgz.is_file(),"Missing packed fixture")
    consumer=ROOT/"consumer";consumer.mkdir()
    (consumer/"package.json").write_text('{"name":"lifeline-synthetic-consumer","version":"1.0.0","private":true}')
    run([node/"bin/node",npm/"bin/npm-cli.js","install","--offline","--ignore-scripts","--no-audit","--no-fund",tgz],consumer,e)
    require(run([node/"bin/node","-e","console.log(require('lifeline-synthetic-archive'))"],consumer,e)=="1500","Installed fixture differs")
    report={"classification":"SCOPED_NPM_TAR_DEPENDENCY_REPLACEMENT","node":"24.24.0","npm":npm_version,"old_tar":original["version"],"new_tar":VERSION,"tar_sha256":sha(p),"dependency_contract":"PASS","offline_pack_install":"PASS","full_candidate_scan":"NOT_RUN","release_authorized":False}
    (OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    transfer=ROOT/"npm-tar-transfer";transfer.mkdir()
    shutil.copyfile(p,transfer/p.name)
    for name in ("registry.json","report.json"):shutil.copyfile(OUT/name,transfer/name)
    (transfer/"SHA256SUMS").write_text("".join(sha(transfer/name)+"  "+name+"\n" for name in (ARCHIVE,"registry.json","report.json")))
    print(json.dumps(report))
if __name__=="__main__":
    require(os.getuid()!=0,"Non-root required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["qualify"]:qualify()
    else:raise SystemExit("Invalid stage")
