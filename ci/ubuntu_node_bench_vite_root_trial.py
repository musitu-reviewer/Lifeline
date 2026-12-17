"""Scoped same-major Vite root upgrade; preserve the already-qualified dependency graph."""
import json, os, pathlib, sys, urllib.parse
import ubuntu_node_bench as original
import ubuntu_node_bench_ws_parent_trial as previous

TARGET="8.2.6"
ROOTS={
  "apps/erpnext/banking":("dependencies","^8.2.4"),
  "apps/erpnext/islands":("dependencies","8.1.6"),
  "apps/frappe/island-toolchain":("devDependencies","^8.1.5"),
  "apps/frappe/studio/frontend":("dependencies","8.0.13"),
}
OLD={"8.0.13","8.1.6","8.2.2","8.2.4"}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def write(name,value):
    (original.OUT/name).write_text(json.dumps(value,indent=2)+"\n")

def readback(stage):
    rows=[]
    for directory in original.DIRS:
        for path in (directory/"node_modules").rglob("package.json"):
            if path.is_symlink() or not path.is_file() or path.parent.name!="vite":continue
            doc=json.loads(path.read_text())
            if doc.get("name")=="vite":
                rows.append({"path":str(path.relative_to(original.BENCH)),"version":doc["version"]})
    require(rows and not any(r["version"] in OLD for r in rows),"Known affected Vite versions still installed")
    for directory in ROOTS:
        p=original.BENCH/directory/"node_modules/vite/package.json"
        require(json.loads(p.read_text())["version"]==TARGET,"Root Vite resolution differs: "+directory)
    result={"classification":"SCOPED_VITE_ROOT_UPGRADE_READBACK","stage":stage,"target":TARGET,"installed":rows,"full_image_scan":"NOT_RUN","release_authorized":False}
    write("vite-root-"+stage+".json",result)
    print(json.dumps(result),flush=True)

def acquire():
    previous.previous.acquire()
    previous.verify("before-vite-upgrade")
    # Reuse the existing lockfile parser and the same registry-origin policy.
    # The Flow root already uses this exact candidate in the recovered image.
    flow=original.BENCH/"apps/frappe/flow/package.json"
    require(json.loads(flow.read_text())["dependencies"]["vite"]==TARGET,"Existing Flow candidate differs")
    js="""const crypto=require('node:crypto');
(async()=>{const url='https://registry.npmjs.org/vite/8.2.6';
const r=await fetch(url,{redirect:'error',signal:AbortSignal.timeout(60000)});
if(!r.ok)throw Error('Vite registry candidate unavailable');
const m=await r.json(),d=m.dist,u=new URL(d.tarball);
if(m.name!=='vite'||m.version!=='8.2.6'||m.deprecated||u.origin!=='https://registry.npmjs.org'||u.username||u.password||u.search||u.hash)throw Error('Unexpected candidate metadata');
const a=await fetch(u,{redirect:'error',signal:AbortSignal.timeout(120000)});
if(!a.ok||!a.body)throw Error('Vite archive unavailable');
const h=crypto.createHash('sha512'),s=crypto.createHash('sha1');let size=0;
for await(const b of a.body){size+=b.length;if(size>64*1024*1024)throw Error('Archive too large');h.update(b);s.update(b)}
if('sha512-'+h.digest('base64')!==d.integrity||s.digest('hex')!==d.shasum)throw Error('Archive hash mismatch');
console.log(JSON.stringify({version:m.version,integrity:d.integrity,resolved:d.tarball+'#'+d.shasum}));})().catch(e=>{console.error(e.message);process.exitCode=1})"""
    candidate=json.loads(original.run("vite-verified-registry-candidate",["node","-e",js],env=original.env()))
    changes=[]
    for directory,(group,old) in ROOTS.items():
        folder=original.BENCH/directory
        manifest=folder/"package.json"
        before=original.sha(manifest)
        data=json.loads(manifest.read_text())
        require(data[group]["vite"]==old,"Unexpected publisher declaration: "+directory)
        data[group]["vite"]=TARGET
        manifest.write_text(json.dumps(data,indent=2)+"\n")
        original.run("vite-root-resolve-"+str(len(changes)),["yarn","install","--ignore-scripts","--non-interactive","--production=false"],folder,original.env(),timeout=1200)
        original.lock_check(folder)
        lock_js="""const fs=require('node:fs'),p=require('/work/security-tools/lockfile/package'),l=p.parse(fs.readFileSync('yarn.lock','utf8'));
if(l.type!=='success')throw Error('Invalid lock');
const row=l.object['vite@8.2.6'];if(!row)throw Error('Exact selector missing');
console.log(JSON.stringify(row))"""
        row=json.loads(original.run("vite-lock-readback-"+str(len(changes)),["node","-e",lock_js],folder,original.env()))
        # Yarn may record the approved registry mirror instead of npm's
        # canonical URL. Accept only the exact same archive path, SHA1 and
        # SHA512, under one of the two previously approved HTTPS origins.
        actual=urllib.parse.urlsplit(row["resolved"])
        expected=urllib.parse.urlsplit(candidate["resolved"])
        diagnostic={"directory":directory,"actual":{k:row.get(k) for k in ("version","integrity","resolved")},"verified":candidate}
        write("vite-candidate-lock-"+str(len(changes))+".json",diagnostic)
        print(json.dumps({"classification":"SCOPED_VITE_CANDIDATE_LOCK_READBACK",**diagnostic}),flush=True)
        require(row["version"]==TARGET and row["integrity"]==candidate["integrity"],"Candidate archive digest differs")
        require(actual.scheme==expected.scheme=="https" and actual.netloc in {"registry.yarnpkg.com","registry.npmjs.org"} and expected.netloc=="registry.npmjs.org" and not actual.query and actual.path==expected.path and actual.fragment==expected.fragment,"Candidate archive locator differs")
        changes.append({"directory":directory,"group":group,"from":old,"to":TARGET,"before_manifest":before,"after_manifest":original.sha(manifest),"lock_sha256":original.sha(folder/"yarn.lock")})
    original.run("vite-preserve-prior-overlay",["node","/probe/yarn_security_overlay.cjs","verify"],env=original.env(True))
    previous.verify("after-vite-upgrade")
    write("yarn-locks.json",[original.lock_check(p) for p in original.DIRS])
    for i,p in enumerate(original.DIRS):
        (original.OUT/f"derived-yarn-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (original.OUT/f"derived-package-{i}.json").write_bytes((p/"package.json").read_bytes())
    write("vite-root-upgrade.json",{"classification":"SCOPED_VITE_EXPLICIT_ROOT_UPGRADE","candidate":candidate,"changes":changes,"release_authorized":False})
    readback("acquired")

def build():
    previous.previous.build()
    previous.verify("offline-built")
    readback("offline-built")
    report=json.loads((original.OUT/"report.json").read_text())
    require(report["bundles"]==86 and report["missing_publisher_bundle_names"]==[],"Desk bundle regression")
    report.update(vite_root_upgrade="PASS_SCOPED",full_candidate_scan="NOT_RUN",release_authorized=False)
    write("report.json",report)

if __name__=="__main__":
    require(os.getuid()!=0 and os.getgid()!=0,"Nonroot qualification required")
    original.OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
