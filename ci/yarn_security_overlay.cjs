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
    const retired=[];
    for(const change of report.changes){
      const directory=path.join(root,change.directory);
      const entries=loadLock(path.join(directory,"yarn.lock"));
      const observed=entries[change.selector];
      if(observed){
        requireOk(observed.version===change.to&&observed.integrity===change.integrity,"Resolver changed approved target: "+change.selector+" observed "+observed.version);
        continue;
      }
      // A patched parent can legitimately stop referencing an old selector
      // (for example PostCSS moving its Nano ID range). Never treat a missing
      // key as fixed by itself. Verify the actual new dependency graph, exact
      // replacement registry integrity and that no old selector is required.
      const [,oldRange]=selector(change.selector);
      const manifest=JSON.parse(fs.readFileSync(path.join(directory,"package.json"),"utf8"));
      const references=[];
      for(const group of ["dependencies","devDependencies","optionalDependencies","peerDependencies"]){
        if(manifest[group]?.[change.name]===oldRange)references.push("root:"+group);
      }
      for(const [key,entry] of Object.entries(entries)){
        for(const group of ["dependencies","optionalDependencies"]){
          if(entry[group]?.[change.name]===oldRange)references.push(key);
        }
      }
      const replacements=Object.entries(entries).filter(([key,entry])=>{
        const [name,range]=selector(key);
        return name===change.name&&semver.validRange(range)&&semver.satisfies(change.to,range)&&
          entry.version===change.to&&entry.integrity===change.integrity;
      }).map(([key])=>key);
      // An explicitly approved, independently archive-verified graph transition
      // is allowed only for the exact retired selector. Every live incoming edge
      // must resolve to one of those exact packages, including root peer edges.
      const exception=(plan.retired_selector_replacements||[]).find(r=>r.directory===change.directory&&r.selector===change.selector&&r.approved_target===change.to);
      let exactTransition=null;
      if(!references.length&&!replacements.length&&exception){
        const evidence=(report.retired_replacement_inputs||[]).find(r=>r.directory===change.directory&&r.selector===change.selector);
        requireOk(evidence&&Array.isArray(evidence.replacements)&&evidence.replacements.length===exception.replacements.length,"Missing exact approved transition acquisition");
        const edges=[];
        for(const group of ["dependencies","devDependencies","optionalDependencies","peerDependencies"]){
          if(Object.hasOwn(manifest[group]||{},change.name))edges.push({parent:"root",group,range:manifest[group][change.name]});
        }
        for(const [key,entry] of Object.entries(entries)){
          for(const group of ["dependencies","optionalDependencies"]){
            if(Object.hasOwn(entry[group]||{},change.name))edges.push({parent:key,group,range:entry[group][change.name]});
          }
        }
        const approved=new Map();
        for(const row of exception.replacements){
          const [name,range]=selector(row.selector);
          const actual=entries[row.selector];
          const acquired=evidence.replacements.find(x=>x.selector===row.selector);
          requireOk(name===change.name&&semver.validRange(range)&&semver.satisfies(row.version,range)&&semver.major(row.version)===semver.major(change.to)&&semver.gte(row.version,change.to),"Invalid approved replacement range");
          requireOk(acquired&&acquired.version===row.version&&acquired.integrity===row.integrity&&actual&&actual.version===row.version&&actual.integrity===row.integrity&&actual.resolved===acquired.resolved,"Exact approved replacement archive differs");
          requireOk(edges.some(e=>e.range===range),"Approved replacement has no incoming edge");
          requireOk(!approved.has(row.selector),"Duplicate approved replacement");
          approved.set(row.selector,row);
        }
        requireOk(edges.length>0&&edges.every(e=>approved.has(change.name+"@"+e.range)),"Unapproved incoming edge to replacement dependency");
        requireOk(Object.keys(entries).filter(k=>selector(k)[0]===change.name).every(k=>approved.has(k)),"Unexpected additional replacement selector");
        exactTransition={directory:change.directory,selector:change.selector,approved_target:change.to,replacements:[...approved.values()],incoming_edges:edges,remaining_references:0,source_failed_run:exception.source_failed_run};
      }
      if(references.length||(!replacements.length&&!exactTransition)){
        const related=Object.entries(entries).filter(([key])=>selector(key)[0]===change.name).map(([key,entry])=>({selector:key,version:entry.version,integrity:entry.integrity||null}));
        const incoming=[];
        for(const [key,entry] of Object.entries(entries))for(const group of ["dependencies","optionalDependencies"]){
          if(Object.hasOwn(entry[group]||{},change.name))incoming.push({parent:key,group,range:entry[group][change.name]});
        }
        const diagnostic={classification:"STRICT_LOCK_READBACK_FAILURE",directory:change.directory,selector:change.selector,approved_target:change.to,old_range_references:references,replacements,related, incoming,release_authorized:false};
        fs.writeFileSync("/work/node-bench-evidence/lock-readback-failure.json",JSON.stringify(diagnostic,null,2)+"\n");
        console.log(JSON.stringify(diagnostic));
      }
      requireOk(!references.length&&(replacements.length||exactTransition),"Missing approved selector without exact graph replacement: "+change.selector);
      if(exactTransition)retired.push(exactTransition);
      else retired.push({directory:change.directory,selector:change.selector,replacements:replacements.sort(),
                    version:change.to,integrity:change.integrity,remaining_references:0});
    }
    report.retired_selectors=retired;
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
  // Acquire and verify the archive bytes for the explicitly approved alternate
  // targets during the online phase. Offline readback cannot add approvals.
  evidence.retired_replacement_inputs=[];
  for(const approval of plan.retired_selector_replacements||[]){
    requireOk(evidence.changes.some(c=>c.directory===approval.directory&&c.selector===approval.selector&&c.to===approval.approved_target),"Transition has no matching planned change");
    const [name]=selector(approval.selector);
    const replacements=[];
    for(const row of approval.replacements){
      const [nextName,range]=selector(row.selector);
      requireOk(nextName===name&&semver.validRange(range)&&semver.satisfies(row.version,range)&&semver.major(row.version)===semver.major(approval.approved_target)&&semver.gte(row.version,approval.approved_target),"Invalid alternate target");
      const next=await metadata(name,row.version);
      requireOk(next&&next.integrity===row.integrity,"Alternate target registry integrity differs");
      replacements.push({selector:row.selector,version:row.version,integrity:row.integrity,resolved:next.resolved});
    }
    evidence.retired_replacement_inputs.push({directory:approval.directory,selector:approval.selector,replacements});
  }
  requireOk(evidence.changes.length>0,"No compatible fixed target available");
  fs.writeFileSync(out,JSON.stringify(evidence,null,2)+"\n");
  console.log(JSON.stringify({classification:evidence.classification,changed_selectors:evidence.changes.length,unresolved_selectors:evidence.unresolved.length,release_authorized:false}));
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
