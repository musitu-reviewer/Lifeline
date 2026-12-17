// Compatible Lodash family publisher candidate trial. No forced resolutions.
const fs=require("node:fs"),crypto=require("node:crypto"),path=require("node:path");
const lock=require("/work/security-tools/lockfile/package");
const semver=require("/opt/node/lib/node_modules/npm/node_modules/semver");
const base="/work/bench";
const dirs=["apps/frappe","apps/erpnext/banking","apps/erpnext/islands","apps/erpnext","apps/frappe/island-toolchain","apps/frappe/studio/frontend","apps/frappe/flow"];
const out="/work/node-bench-evidence";
function need(ok,msg){if(!ok)throw Error(msg)}
function read(root){const p=lock.parse(fs.readFileSync(path.join(root,"yarn.lock"),"utf8"));need(p.type==="success","Invalid lock");return p.object}
function split(k){let i=k.indexOf("@",k.startsWith("@")?1:0);need(i>0,"Invalid selector");return [k.slice(0,i),k.slice(i+1)]}
const names=["lodash","lodash-es"],floor="4.18.0";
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
 const mode=process.argv[2],file=path.join(out,"lodash-family-plan.json");
 const graphs=dirs.map(directory=>({directory,entries:read(path.join(base,directory))}));
 const affected=graphs.flatMap(g=>Object.entries(g.entries).filter(([k,e])=>names.includes(split(k)[0])&&semver.valid(e.version)&&semver.lt(e.version,floor)).map(([k,e])=>({directory:g.directory,key:k,name:split(k)[0],range:split(k)[1],version:e.version})));
 if(mode==="apply"){
  const registry={};
  for(const name of names){
   const r=await fetch("https://registry.npmjs.org/"+name,{redirect:"error",signal:AbortSignal.timeout(60000)});need(r.ok,"Registry unavailable");
   const raw=await r.text();need(Buffer.byteLength(raw)<32*1024*1024,"Registry size");
   const data=JSON.parse(raw);
   registry[name]=Object.values(data.versions).filter(m=>semver.valid(m.version)&&!semver.prerelease(m.version)&&!m.deprecated&&semver.major(m.version)===4&&semver.gte(m.version,floor)).map(m=>m.version).sort(semver.rcompare);
  }
  const common=registry.lodash.filter(v=>registry["lodash-es"].includes(v)&&affected.every(e=>semver.validRange(e.range)&&semver.satisfies(v,e.range)));
  const plan={classification:"SCOPED_LODASH_FAMILY_PLAN",affected,available:registry,compatible_common:common,release_authorized:false};
  fs.writeFileSync(file,JSON.stringify(plan,null,2)+"\n");console.log(JSON.stringify(plan));
  need(affected.length>0,"Affected lock graph absent; inspect existing evidence");
  need(common.length>0,"No common nondeprecated fixed publisher version satisfies the actual ranges");
  const version=common[0],approved={};for(const name of names)approved[name]=await metadata(name,version);
  for(const g of graphs){
   let changed=false;
   for(const e of affected.filter(e=>e.directory===g.directory)){
    g.entries[e.key]=approved[e.name].entry;changed=true;
   }
   if(changed)fs.writeFileSync(path.join(base,g.directory,"yarn.lock"),lock.stringify(g.entries));
  }
  fs.writeFileSync(file,JSON.stringify({...plan,version,approved},null,2)+"\n");
 }else if(mode==="verify"){
  const plan=JSON.parse(fs.readFileSync(file,"utf8")),installed=[];
  need(!affected.length,"Affected Lodash selector remains");
  for(const e of plan.affected){
   const row=graphs.find(g=>g.directory===e.directory).entries[e.key],a=plan.approved[e.name];
   need(row&&row.version===a.version&&row.integrity===a.entry.integrity&&semver.satisfies(row.version,e.range),"Qualified Lodash lock mismatch "+e.key);
  }
  function walk(root,folder){for(const x of fs.readdirSync(folder,{withFileTypes:true})){if(x.isSymbolicLink()||!x.isDirectory())continue;const p=path.join(folder,x.name);if(x.name.startsWith("@")){walk(root,p);continue}const f=path.join(p,"package.json");if(fs.existsSync(f)){const m=JSON.parse(fs.readFileSync(f,"utf8"));if(names.includes(m.name)){need(semver.valid(m.version)&&semver.gte(m.version,floor),"Affected installed Lodash version");installed.push({name:m.name,version:m.version,path:p.slice(base.length+1)});}if(fs.existsSync(path.join(p,"node_modules")))walk(root,path.join(p,"node_modules"));}}}
  for(const d of dirs)walk(d,path.join(base,d,"node_modules"));
  need(installed.length>0,"No installed package evidence");
  const report={classification:"SCOPED_LODASH_FAMILY_READBACK",installed,release_authorized:false,full_image_scan:"NOT_RUN"};
  fs.writeFileSync(path.join(out,"lodash-family-readback.json"),JSON.stringify(report,null,2)+"\n");console.log(JSON.stringify(report));
 }else throw Error("Exact mode required");
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
