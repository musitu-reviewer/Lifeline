// Apply explicit scanner-derived version changes only when original semver
// permits them. No wildcard resolutions, forced cross-major upgrades or ignores.
const fs=require("node:fs");
const crypto=require("node:crypto");
const path=require("node:path");
const lock=require("/work/security-tools/lockfile/package");
const semver=require("/opt/node/lib/node_modules/npm/node_modules/semver");
const plan=JSON.parse(fs.readFileSync("/probe/yarn-security-plan.json","utf8"));
const root="/work/bench";
const dirs=["apps/frappe","apps/erpnext/banking","apps/erpnext/islands","apps/erpnext","apps/frappe/island-toolchain","apps/frappe/studio/frontend","apps/frappe/flow"];
const requireOk=(v,m)=>{if(!v)throw new Error(m)};
const sha=(bytes)=>crypto.createHash("sha256").update(bytes).digest("hex");
function loadLock(file){
  const data=lock.parse(fs.readFileSync(file,"utf8"));
  requireOk(data.type==="success" && data.object && Object.keys(data.object).length,"Invalid Yarn lock");
  return data.object;
}
function selector(key){
  const i=key.indexOf("@",key.startsWith("@")?1:0);
  requireOk(i>0,"Unexpected lock selector");
  return [key.slice(0,i),key.slice(i+1)];
}
const cache=new Map();
async function metadata(name,version){
  const key=name+"@"+version;
  if(cache.has(key))return cache.get(key);
  const url="https://registry.npmjs.org/"+encodeURIComponent(name)+"/"+version;
  const r=await fetch(url,{redirect:"error",signal:AbortSignal.timeout(60000)});
  if(r.status===404){cache.set(key,null);console.log(JSON.stringify({package:key,status:"TARGET_NOT_PUBLISHED"}));return null}
  requireOk(r.ok,"Registry metadata unavailable");
  const raw=await r.text();requireOk(Buffer.byteLength(raw)<=8*1024*1024,"Metadata size");
  const m=JSON.parse(raw);
  requireOk(m.name===name && m.version===version,"Unexpected target identity: "+key);
  if(m.deprecated){cache.set(key,null);console.log(JSON.stringify({package:key,status:"DEPRECATED_TARGET_NOT_ADMITTED"}));return null;}
  const d=m.dist; const u=new URL(d.tarball);
  requireOk(u.origin==="https://registry.npmjs.org" && !u.username && !u.password && !u.search && !u.hash,"Unexpected registry tarball");
  requireOk(/^sha512-[A-Za-z0-9+/=]+$/.test(d.integrity)&&Buffer.from(d.integrity.slice(7),"base64").length===64&&/^[a-f0-9]{40}$/.test(d.shasum),"Unbound registry target");
  const p=await fetch(u,{redirect:"error",signal:AbortSignal.timeout(120000)});
  requireOk(p.ok && p.body,"Target archive unavailable");
  const h=crypto.createHash("sha512"),h1=crypto.createHash("sha1");let size=0;
  for await(const chunk of p.body){size+=chunk.length;requireOk(size<=64*1024*1024,"Archive size");h.update(chunk);h1.update(chunk)}
  requireOk("sha512-"+h.digest("base64")===d.integrity&&h1.digest("hex")===d.shasum,"Target archive digest mismatch");
  const result={version,resolved:d.tarball+"#"+d.shasum,integrity:d.integrity};
  const deps={...(m.dependencies||{})};
  for(const k of Object.keys(m.optionalDependencies||{}))delete deps[k];
  if(Object.keys(deps).length)result.dependencies=deps;
  if(Object.keys(m.optionalDependencies||{}).length)result.optionalDependencies=m.optionalDependencies;
  cache.set(key,result);return result;
}
async function main(){
  requireOk(plan.classification==="COMBINED_SCAN_DEPENDENCY_UPDATE_TRIAL"&&plan.release_authorized===false,"Wrong plan");
  const mode=process.argv[2];
  const out="/work/node-bench-evidence/security-overlay.json";
  if(mode==="verify"){
    const report=JSON.parse(fs.readFileSync(out,"utf8"));
    for(const change of report.changes){
      const observed=loadLock(path.join(root,change.directory,"yarn.lock"))[change.selector];
      requireOk(observed&&observed.version===change.to&&observed.integrity===change.integrity,"Resolver changed approved target: "+change.selector);
    }
    report.resolved_locks=dirs.map(directory=>({directory,sha256:sha(fs.readFileSync(path.join(root,directory,"yarn.lock")))}));
    report.lock_resolution="PASS";
    fs.writeFileSync(out,JSON.stringify(report,null,2)+"\n");
    console.log(JSON.stringify({classification:report.classification,changed_selectors:report.changes.length,unresolved_selectors:report.unresolved.length,lock_resolution:report.lock_resolution,release_authorized:false}));
    return;
  }
  requireOk(mode==="apply","Exact mode required");
  const evidence={classification:"SCOPED_YARN_SECURITY_LOCK_DERIVATION",source_run:plan.source_run,changes:[],unresolved:[],original_locks:[],release_authorized:false,full_runtime_scan:"NOT_RUN"};
  for(const directory of dirs){
    const file=path.join(root,directory,"yarn.lock"),original=fs.readFileSync(file);
    const entries=loadLock(file);evidence.original_locks.push({directory,sha256:sha(original)});
    let changed=false;
    for(const [key,value] of Object.entries(entries)){
      const [name,range]=selector(key);
      const target=plan.targets[name]?.[value.version];
      if(!target)continue;
      const row={directory,selector:key,name,from:value.version,to:target};
      // Vue's server renderer has exact sibling/peer constraints; qualify
      // the whole synchronized Vue package family in a separate update.
      if(name==="@vue/server-renderer"||!semver.validRange(range)||!semver.satisfies(target,range)||semver.major(target)!==semver.major(value.version)){
        evidence.unresolved.push({...row,reason:"PARENT_OR_SYNCHRONIZED_FAMILY_UPGRADE_REQUIRED"});continue;
      }
      const next=await metadata(name,target);
      if(!next){evidence.unresolved.push({...row,reason:"FIXED_VERSION_UNAVAILABLE_OR_DEPRECATED"});continue;}
      entries[key]=next;evidence.changes.push({...row,integrity:next.integrity});changed=true;
    }
    if(changed){
      fs.writeFileSync(file,lock.stringify(entries));
      const readback=loadLock(file);
      for(const row of evidence.changes.filter(x=>x.directory===directory))requireOk(readback[row.selector].version===row.to,"Derived lock readback mismatch");
    }
  }
  requireOk(evidence.changes.length>0,"No compatible fixed target available");
  fs.writeFileSync(out,JSON.stringify(evidence,null,2)+"\n");
  console.log(JSON.stringify({classification:evidence.classification,changed_selectors:evidence.changes.length,unresolved_selectors:evidence.unresolved.length,release_authorized:false}));
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
