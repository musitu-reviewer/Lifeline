"""Qualify explicit security-derived Yarn locks without altering recovered source."""
import base64,hashlib,json,pathlib,subprocess,sys,tarfile,urllib.parse,urllib.request
import ubuntu_node_bench as original
ROOT=pathlib.Path("/work")
TOOLS=ROOT/"security-tools"
OUT=ROOT/"node-bench-evidence"
def require(v,m):
    if not v:raise ValueError(m)
def read_url(url,limit):
    with urllib.request.urlopen(url,timeout=90) as r:
        require(r.geturl()==url,"Unexpected registry redirect")
        raw=r.read(limit+1)
    require(0<len(raw)<=limit,"Registry input size")
    return raw
def acquire_parser():
    TOOLS.mkdir()
    name="@yarnpkg/lockfile";version="1.1.0"
    url="https://registry.npmjs.org/"+urllib.parse.quote(name,safe="")+"/"+version
    m=json.loads(read_url(url,4*1024*1024))
    require(m["name"]==name and m["version"]==version and not m.get("dependencies"),"Unexpected parser closure")
    d=m["dist"];u=urllib.parse.urlsplit(d["tarball"])
    require(u.scheme=="https" and u.netloc=="registry.npmjs.org" and not u.query and not u.fragment,"Unexpected parser source")
    raw=read_url(d["tarball"],8*1024*1024)
    require(d["integrity"]=="sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode() and d["shasum"]==hashlib.sha1(raw).hexdigest(),"Parser integrity mismatch")
    archive=TOOLS/"lockfile.tgz";archive.write_bytes(raw)
    dest=TOOLS/"lockfile";dest.mkdir()
    with tarfile.open(archive) as t:t.extractall(dest,filter="data")
    p=json.loads((dest/"package/package.json").read_text())
    require(p["name"]==name and p["version"]==version,"Parser identity mismatch")
    (OUT/"security-tool-input.json").write_text(json.dumps({"name":name,"version":version,"sha512":d["integrity"]},indent=2))
def acquire():
    original.acquire()
    acquire_parser()
    original.run("security-lock-derivation",["/opt/node/bin/node","/probe/yarn_security_overlay.cjs","apply"],env=original.env(),timeout=1800)
    report=json.loads((OUT/"security-overlay.json").read_text())
    changed={x["directory"] for x in report["changes"]}
    for i,p in enumerate(original.DIRS):
        if str(p.relative_to(original.BENCH)) in changed:
            original.run(f"security-yarn-resolve-{i}",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],p,original.env(),timeout=1200)
    # Preserve actual resolver output even when the strict readback rejects it.
    # These are public recovered dependency declarations, not credentials.
    for i,p in enumerate(original.DIRS):
        original.lock_check(p)
        (OUT/f"resolved-before-readback-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (OUT/f"resolved-before-readback-{i}.json").write_bytes((p/"package.json").read_bytes())
    original.run("security-lock-readback",["/opt/node/bin/node","/probe/yarn_security_overlay.cjs","verify"],env=original.env(True))
    # Revalidate all registry provenance/integrity declarations in the new
    # frozen closure; the old hashes remain in security-overlay.json.
    saved=[original.lock_check(p) for p in original.DIRS]
    (OUT/"yarn-locks.json").write_text(json.dumps(saved,indent=2))
    for i,p in enumerate(original.DIRS):
        (OUT/f"derived-yarn-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
def build():
    original.run("security-lock-frozen-readback",["/opt/node/bin/node","/probe/yarn_security_overlay.cjs","verify"],env=original.env(True))
    original.build()
    original.run("security-lock-post-build-readback",["/opt/node/bin/node","/probe/yarn_security_overlay.cjs","verify"],env=original.env(True))
    report=json.loads((OUT/"report.json").read_text())
    overlay=json.loads((OUT/"security-overlay.json").read_text())
    report.update(security_overlay="COMPATIBLE_LOCK_UPDATE_BUILD",changed_selectors=len(overlay["changes"]),unresolved_selectors=len(overlay["unresolved"]),full_candidate_scan="NOT_RUN",release_authorized=False)
    (OUT/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=="__main__":
    require(original.os.getuid()!=0 and original.os.getgid()!=0,"Non-root trial required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
