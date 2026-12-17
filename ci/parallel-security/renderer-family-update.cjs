// Synchronized publisher-compatible studio family update. No forced resolutions.
const fs=require("node:fs"),crypto=require("node:crypto"),path=require("node:path");
const lock=require("/work/security-tools/lockfile/package");
const semver=require("/opt/node/lib/node_modules/npm/node_modules/semver");
const root="/work/bench/apps/frappe/studio/frontend";
const out="/work/node-bench-evidence";
function need(ok,msg){if(!ok)throw Error(msg)}
function read(){const p=lock.parse(fs.readFileSync(path.join(root,"yarn.lock"),"utf8"));need(p.type==="success","Invalid lock");return p.object}
function split(k){let i=k.indexOf("@",k.startsWith("@")?1:0);need(i>0,"Invalid selector");return [k.slice(0,i),k.slice(i+1)]}
function target(name,version){if(name.startsWith("@tiptap/")&&version==="3.30.1")return "3.30.5";if((name==="vue"||name.startsWith("@vue/"))&&version==="3.5.41")return "3.5.42";return null}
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
 const mode=process.argv[2],file=path.join(out,"studio-family-plan.json");
 const entries=read();
 if(mode==="apply"){
  const approved={},changes=[],retire=[];
  for(const [key,value] of Object.entries(entries)){
   const [name,range]=split(key),to=target(name,value.version);if(!to)continue;
   if(!approved[name])approved[name]=await metadata(name,to);
   if(semver.validRange(range)&&semver.satisfies(to,range)){entries[key]=approved[name].entry;changes.push({key,from:value.version,to,integrity:approved[name].entry.integrity})}
   else retire.push({key,name,range,old:value.version});
  }
  need(changes.some(x=>x.key.startsWith("vue@"))&&changes.some(x=>x.key.startsWith("@tiptap/starter-kit@")),"Expected parent edges absent");
  // Yarn otherwise resolves newly introduced or differently ranged edges to
  // unrelated versions. Seed each compatible selector from authenticated
  // publisher metadata, including dependencies of the replacement parents.
  // Never edit publisher manifests or override an incompatible range.
  const manifest=JSON.parse(fs.readFileSync(path.join(root,"package.json")));
  const edgeChanges=[];
  function seed(name,range,parent){
   const a=approved[name];if(!a||!semver.validRange(range)||!semver.satisfies(a.version,range))return;
   const key=name+"@"+range,old=entries[key];
   if(old&&old.version===a.version&&old.integrity===a.entry.integrity)return;
   entries[key]=a.entry;
   edgeChanges.push({key,parent,from:old?.version??null,to:a.version,integrity:a.entry.integrity});
  }
  for(const [key] of Object.entries(entries)){const [name,range]=split(key);seed(name,range,"existing-selector");}
  for(const [parent,e] of Object.entries(entries))for(const group of ["dependencies","optionalDependencies"])for(const [name,range] of Object.entries(e[group]||{}))seed(name,range,parent);
  for(const group of ["dependencies","devDependencies","optionalDependencies"])for(const [name,range] of Object.entries(manifest[group]||{}))seed(name,range,"root");
  need(edgeChanges.length>0,"Expected missing compatible family selectors absent");
  changes.push(...edgeChanges);
  // Keep the previously approved core 3.30.5 target. Seed every newly
  // introduced compatible incoming family edge with its verified candidate;
  // otherwise Yarn may select an unrelated newer sibling for a caret range.
  const seeded=[];
  for(const [parent,value] of Object.entries(entries)){
   for(const group of ["dependencies","optionalDependencies"]){
    for(const [name,range] of Object.entries(value[group]||{})){
     const candidate=approved[name];
     if(!candidate||!semver.validRange(range)||!semver.satisfies(candidate.version,range))continue;
     const key=name+"@"+range;
     if(!entries[key]||entries[key].version!==candidate.version||entries[key].integrity!==candidate.entry.integrity){
       entries[key]=candidate.entry;seeded.push({parent,key,version:candidate.version,integrity:candidate.entry.integrity});
     }
    }
   }
  }
  // Preserve old exact selectors until Yarn reconstructs the actual graph; no
  // alteration of any publisher range or forced resolution is allowed.
  fs.writeFileSync(file,JSON.stringify({classification:"SCOPED_STUDIO_FAMILY_PLAN",approved,changes,retire,seeded,release_authorized:false},null,2)+"\n");
  fs.writeFileSync(path.join(root,"yarn.lock"),lock.stringify(entries));
 }else if(mode==="verify"){
  const plan=JSON.parse(fs.readFileSync(file,"utf8")),manifest=JSON.parse(fs.readFileSync(path.join(root,"package.json")));
  const remaining=[],observed=[],bad=[];
  for(const [key,e] of Object.entries(entries)){
   const [name,range]=split(key);
   if(target(name,e.version))remaining.push({key,version:e.version});
   if(plan.approved[name]&&e.version===plan.approved[name].version){
    const a=plan.approved[name].entry;
    need(e.integrity===a.integrity&&semver.validRange(range)&&semver.satisfies(e.version,range),"Family identity mismatch "+key);
    observed.push({key,version:e.version,integrity:e.integrity});
   }
   for(const group of ["dependencies","optionalDependencies"]){
    for(const [child,r] of Object.entries(e[group]||{})){
     if(!plan.approved[child])continue;
     const item=entries[child+"@"+r];
     if(!item||item.version!==plan.approved[child].version||!semver.satisfies(item.version,r))bad.push({parent:key,child,range:r,observed:item?.version});
    }
   }
  }
  for(const group of ["dependencies","devDependencies","optionalDependencies"]){
   for(const [name,r] of Object.entries(manifest[group]||{}))if(plan.approved[name]&&(!entries[name+"@"+r]||entries[name+"@"+r].version!==plan.approved[name].version))bad.push({parent:"root",name,range:r});
  }
  const installed=[];
  function walk(d){for(const x of fs.readdirSync(d,{withFileTypes:true})){if(x.isSymbolicLink()||!x.isDirectory())continue;const p=path.join(d,x.name);if(x.name==="node_modules"||x.name.startsWith("@")){walk(p);continue}const f=path.join(p,"package.json");if(fs.existsSync(f)){const m=JSON.parse(fs.readFileSync(f,"utf8"));if(plan.approved[m.name]){installed.push({name:m.name,version:m.version,path:path.relative(root,p)});if(m.version!==plan.approved[m.name].version)bad.push({path:p,version:m.version});}if(fs.existsSync(path.join(p,"node_modules")))walk(path.join(p,"node_modules"));}}}
  walk(path.join(root,"node_modules"));
  const report={classification:"SCOPED_STUDIO_FAMILY_READBACK",remaining,observed,installed,bad,release_authorized:false};
  fs.writeFileSync(path.join(out,"studio-family-readback.json"),JSON.stringify(report,null,2)+"\n");console.log(JSON.stringify(report));
  need(!remaining.length&&!bad.length&&installed.some(x=>x.name==="@tiptap/core")&&installed.some(x=>x.name==="@vue/server-renderer"),"Synchronized family graph incomplete");
 }else throw Error("Exact mode required");
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
