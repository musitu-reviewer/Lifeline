// Publisher-compatible banking SDK parent update. No forced resolutions.
const fs=require("node:fs"),crypto=require("node:crypto"),path=require("node:path");
const lock=require("/work/security-tools/lockfile/package");
const semver=require("/opt/node/lib/node_modules/npm/node_modules/semver");
const root="/work/bench/apps/erpnext/banking";
const out="/work/node-bench-evidence";
function need(ok,msg){if(!ok)throw Error(msg)}
function read(){const p=lock.parse(fs.readFileSync(path.join(root,"yarn.lock"),"utf8"));need(p.type==="success","Invalid lock");return p.object}
function split(k){let i=k.indexOf("@",k.startsWith("@")?1:0);need(i>0,"Invalid selector");return [k.slice(0,i),k.slice(i+1)]}
function target(name,version){if(name.startsWith("@tiptap/")&&version==="3.30.1")return "3.31.3";if((name==="vue"||name.startsWith("@vue/"))&&version==="3.5.41")return "3.5.42";return null}
async function metadata(name,version){
 const r=await fetch("https://registry.npmjs.org/"+encodeURIComponent(name)+"/"+version,{redirect:"error",signal:AbortSignal.timeout(60000)});
 need(r.ok,"Missing synchronized release "+name+"@"+version);
 const m=await r.json(),d=m.dist,u=new URL(d.tarball);
 need(m.name===name&&m.version===version&&!m.deprecated&&u.origin==="https://registry.npmjs.org"&&!u.username&&!u.password&&!u.search&&!u.hash,"Unapproved registry identity "+name);
 need(/^sha512-[A-Za-z0-9+/=]+$/.test(d.integrity)&&/^[a-f0-9]{40}$/.test(d.shasum),"Missing digest");
 const a=await fetch(u,{redirect:"error",signal:AbortSignal.timeout(120000)});need(a.ok&&a.body,"Archive unavailable");
 const h=crypto.createHash("sha512"),s=crypto.createHash("sha1");let bytes=0;
 for await(const b of a.body){bytes+=b.length;need(bytes<=64*1024*1024,"Archive size");h.update(b);s.update(b)}
 need("sha512-"+h.digest("base64")===d.integrity&&s.digest("hex")===d.shasum,"Archive digest mismatch "+name);
 let entry={version,resolved:d.tarball+"#"+d.shasum,integrity:d.integrity};
 const deps={...m.dependencies};for(const k of Object.keys(m.optionalDependencies||{}))delete deps[k];
 if(Object.keys(deps).length)entry.dependencies=deps;
 if(Object.keys(m.optionalDependencies||{}).length)entry.optionalDependencies=m.optionalDependencies;
 return {entry,peers:m.peerDependencies||{},name,version};
}
async function main(){
 const mode=process.argv[2],file=path.join(out,"banking-parent-plan.json");
 const manifest=JSON.parse(fs.readFileSync(path.join(root,"package.json"),"utf8")),entries=read();
 const originalRange=manifest.dependencies["frappe-react-sdk"];
 if(mode==="apply")need(originalRange==="^1.17.1","Publisher SDK range changed");
 if(mode==="apply"){
  const r=await fetch("https://registry.npmjs.org/frappe-react-sdk",{redirect:"error",signal:AbortSignal.timeout(60000)});need(r.ok,"Registry unavailable");
  const raw=await r.text();need(Buffer.byteLength(raw)<32*1024*1024,"Registry size");
  const data=JSON.parse(raw);
  // The existing range has no compatible publisher release. A newer direct
  // dependency may be evaluated as an explicit application migration, not as
  // a forced transitive resolution or an edited upstream package manifest.
  const baseline=semver.minVersion(originalRange);
  need(baseline,"Invalid banking SDK baseline");
  const candidates=Object.values(data.versions).filter(m=>m.name==="frappe-react-sdk"&&semver.valid(m.version)&&!semver.prerelease(m.version)&&!m.deprecated&&semver.gte(m.version,baseline)).sort((a,b)=>semver.rcompare(a.version,b.version));
  const examined=candidates.map(m=>({version:m.version,in_original_range:semver.satisfies(m.version,originalRange),socket_range:m.dependencies?.["socket.io-client"]||null,compatible:!!semver.validRange(m.dependencies?.["socket.io-client"]||"INVALID")&&semver.satisfies("4.8.4",m.dependencies?.["socket.io-client"]||"INVALID")}));
  const chosen=examined.find(m=>m.compatible&&m.in_original_range)||examined.find(m=>m.compatible);
  const plan={classification:"SCOPED_BANKING_PARENT_PLAN",examined,chosen:chosen||null,release_authorized:false};
  fs.writeFileSync(file,JSON.stringify(plan,null,2)+"\n");console.log(JSON.stringify(plan));
  need(chosen,"No published compatible banking SDK parent permits qualified Socket.IO 4.8.4");
  const approved={};
  for(const [name,v] of [["frappe-react-sdk",chosen.version],["socket.io-client","4.8.4"],["engine.io-client","6.6.9"],["ws","8.23.3"]])approved[name]=await metadata(name,v);
  const chain=["frappe-react-sdk","socket.io-client","engine.io-client","ws"];
  const migratedRange=chosen.in_original_range?originalRange:chosen.version;
  const edges={};
  for(let i=0;i<chain.length;i++){
   const name=chain[i],range=i===0?migratedRange:approved[chain[i-1]].entry.dependencies?.[name],candidate=approved[name];
   need(semver.validRange(range)&&semver.satisfies(candidate.version,range),"Parent range rejects "+name);
   const selector=name+"@"+range;entries[selector]=candidate.entry;edges[name]=selector;
  }
  fs.writeFileSync(path.join(root,"yarn.lock"),lock.stringify(entries));
  if(migratedRange!==originalRange){
   manifest.dependencies["frappe-react-sdk"]=migratedRange;
   fs.writeFileSync(path.join(root,"package.json"),JSON.stringify(manifest,null,2)+"\n");
  }
  fs.writeFileSync(file,JSON.stringify({...plan,approved,edges,original_range:originalRange,qualified_root_range:migratedRange,explicit_root_migration:migratedRange!==originalRange},null,2)+"\n");
 }else if(mode==="verify"){
  const plan=JSON.parse(fs.readFileSync(file,"utf8")),observed=[];
  need(originalRange===plan.qualified_root_range,"Unexpected banking root migration");
  const {createRequire}=require("node:module");let req=createRequire(path.join(root,"package.json"));
  for(const name of ["frappe-react-sdk","socket.io-client","engine.io-client","ws"]){
   const a=plan.approved[name],e=entries[plan.edges[name]];
   need(e&&e.version===a.version&&e.integrity===a.entry.integrity,"Lock mismatch "+name);
   // Some package exports omit package.json; use the actual resolved entry
   // and walk to the matching package boundary.
   let p=path.dirname(req.resolve(name)),pkg=null;
   while(p.startsWith(root+"/")){
    const f=path.join(p,"package.json");
    if(fs.existsSync(f)){const m=JSON.parse(fs.readFileSync(f,"utf8"));if(m.name===name){pkg=m;break}}
    p=path.dirname(p);
   }
   need(pkg&&pkg.version===a.version,"Actual banking dependency mismatch "+name);
   req=createRequire(path.join(p,"package.json"));observed.push({name,version:pkg.version,path:path.relative(root,p)});
  }
  const remaining=Object.entries(entries).filter(([k,e])=>split(k)[0]==="ws"&&semver.valid(e.version)&&semver.major(e.version)===8&&semver.lt(e.version,"8.23.0")).map(([k,e])=>({key:k,version:e.version}));
  const report={classification:"SCOPED_BANKING_PARENT_READBACK",observed,remaining,release_authorized:false};
  fs.writeFileSync(path.join(out,"banking-parent-readback.json"),JSON.stringify(report,null,2)+"\n");console.log(JSON.stringify(report));need(!remaining.length,"Old banking WebSocket lock entries remain");
 }else throw Error("Exact mode required");
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
