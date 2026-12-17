"""Scoped banking build against explicitly versioned downstream SDK source."""
import json,os,pathlib,shutil,sys
import ubuntu_node_bench as original
import ubuntu_node_bench_vite_root_trial as previous
ROOT=original.BENCH/"apps/erpnext/banking"
OUT=original.OUT
def verify(stage):
    js=r"""
const fs=require('node:fs'),p=require('node:path'),{createRequire}=require('node:module');
const semver=require('/opt/node/lib/node_modules/npm/node_modules/semver');
const lock=require('/work/security-tools/lockfile/package');
const parsed=lock.parse(fs.readFileSync('yarn.lock','utf8'));
if(parsed.type!=='success')throw Error('Invalid lock');
let req=createRequire(p.resolve('package.json')),rows=[],prior=JSON.parse(fs.readFileSync('package.json'));
for(const name of ['frappe-react-sdk','socket.io-client','engine.io-client','ws']){
 let dir=p.dirname(req.resolve(name)),doc;
 while(dir.startsWith(process.cwd()+'/')){
  const file=p.join(dir,'package.json');
  if(fs.existsSync(file)){const m=JSON.parse(fs.readFileSync(file));if(m.name===name&&semver.valid(m.version)){doc=m;break}}
  dir=p.dirname(dir);
 }
 if(!doc)throw Error('Missing dependency '+name);
 const range=prior.dependencies[name];
 if(name==='frappe-react-sdk'){
  if(range!=='file:./lifeline-sdk-source/package'||doc.version!=='1.17.1-lifeline.1')throw Error('Wrong downstream identity');
 }else{
  if(!semver.validRange(range)||!semver.satisfies(doc.version,range))throw Error('Incompatible dependency '+JSON.stringify({name,actual:doc.version,range,parent:prior.name,parentVersion:prior.version,path:p.relative(process.cwd(),dir)}));
  const e=parsed.object[name+'@'+range];if(!e||e.version!==doc.version||!e.integrity?.startsWith('sha512-'))throw Error('Unbound registry dependency '+name);
  const u=new URL(e.resolved);if(!['https://registry.npmjs.org','https://registry.yarnpkg.com'].includes(u.origin)||u.username||u.password||u.search||!/^#[a-f0-9]{40}$/.test(u.hash))throw Error('Unexpected archive source');
  if(name==='socket.io-client'&&doc.version!=='4.8.4'||name==='engine.io-client'&&!semver.satisfies(doc.version,'^6.6.9')||name==='ws'&&!semver.satisfies(doc.version,'^8.23.0'))throw Error('Unqualified dependency version '+name);
 }
 rows.push({name,version:doc.version,range,path:p.relative(process.cwd(),dir)});
 prior=doc;req=createRequire(p.join(dir,'package.json'));
}
const old=Object.entries(parsed.object).filter(([k,v])=>k.startsWith('ws@')&&semver.valid(v.version)&&semver.major(v.version)===8&&semver.lt(v.version,'8.23.0'));
if(old.length)throw Error('Old WebSocket graph remains');
console.log(JSON.stringify(rows))
"""
    rows=json.loads(original.run("downstream-sdk-"+stage,["node","-e",js],ROOT,original.env(True)))
    report={"classification":"SCOPED_DOWNSTREAM_BANKING_CHAIN","stage":stage,"chain":rows,"native_banking_acceptance":"NOT_RUN","independent_review":"REQUIRED","release_authorized":False}
    previous.write("banking-downstream-"+stage+".json",report)
    print(json.dumps(report),flush=True)
def acquire():
    previous.acquire()
    original.run("downstream-sdk-source",[sys.executable,"/probe/banking_sdk_downstream.py"],ROOT,original.env(),timeout=180)
    # Reconstruct the banking install from the new local SDK and existing lock;
    # do not carry stale hoisted packages from the preceding Vite trial.
    modules=ROOT/"node_modules"
    previous.require(modules.is_dir() and not modules.is_symlink(),"Expected local dependency tree")
    shutil.rmtree(modules)
    original.run("downstream-sdk-install",["yarn","install","--force","--ignore-scripts","--non-interactive","--production=false"],ROOT,original.env(),timeout=1200)
    original.run("downstream-sdk-chain-derive",["node","/probe/banking-downstream-chain.cjs"],ROOT,original.env(),timeout=600)
    original.run("downstream-sdk-chain-resolve",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],ROOT,original.env(),timeout=1200)
    (OUT/"downstream-banking-yarn.lock").write_bytes((ROOT/"yarn.lock").read_bytes())
    (OUT/"downstream-banking-package.json").write_bytes((ROOT/"package.json").read_bytes())
    verify("acquired")
def build():
    modules=ROOT/"node_modules"
    previous.require(modules.is_dir() and not modules.is_symlink(),"Expected local dependency tree")
    shutil.rmtree(modules)
    original.run("downstream-sdk-offline",["yarn","install","--offline","--frozen-lockfile","--ignore-scripts","--force","--non-interactive","--production=false"],ROOT,original.env(True),timeout=1200)
    previous.require((ROOT/"yarn.lock").read_bytes()==(OUT/"downstream-banking-yarn.lock").read_bytes(),"Offline lock drift")
    verify("offline")
    original.run("downstream-banking-build",["yarn","build"],ROOT,original.env(True),timeout=900)
    html=original.ERPNEXT/"erpnext/public/banking/index.html"
    previous.require(html.is_file() and html.stat().st_size>0,"Banking output absent")
    previous.write("downstream-banking-build.json",{"classification":"SCOPED_DOWNSTREAM_BANKING_BUILD","banking_bundle":"PASS","entry_sha256":original.sha(html),"all_86_desk_bundles":"NOT_RUN","native_banking_acceptance":"NOT_RUN","independent_review":"REQUIRED","release_authorized":False})
if __name__=="__main__":
    previous.require(os.getuid()!=0 and os.getgid()!=0,"Nonroot qualification required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
