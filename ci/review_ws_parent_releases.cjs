// Read-only dependency compatibility review of preserved synthetic build locks.
const fs=require("node:fs");
const path=require("node:path");
const crypto=require("node:crypto");
const {createRequire}=require("node:module");
const root=process.argv[2],out=process.argv[3],parser=process.argv[4],npmManifest=process.argv[5];
const lock=require(path.resolve(parser));
const semver=createRequire(path.resolve(npmManifest))("semver");
const dirs=["apps/frappe","apps/erpnext/banking","apps/erpnext/islands","apps/erpnext","apps/frappe/island-toolchain","apps/frappe/studio/frontend","apps/frappe/flow"];
const target="8.23.0";
function requireOk(ok,msg){if(!ok)throw Error(msg)}
function split(s){let i=s.indexOf("@",s.startsWith("@")?1:0);requireOk(i>0,"Invalid selector");return [s.slice(0,i),s.slice(i+1)]}
const cache=new Map();
async function releases(name){
 if(cache.has(name))return cache.get(name);
 const url="https://registry.npmjs.org/"+encodeURIComponent(name);
 const response=await fetch(url,{headers:{accept:"application/vnd.npm.install-v1+json"},redirect:"error",signal:AbortSignal.timeout(60000)});
 requireOk(response.ok,"Registry metadata failed");
 const raw=await response.text();requireOk(Buffer.byteLength(raw)<=32*1024*1024,"Oversized registry metadata");
 const data=JSON.parse(raw);requireOk(data.name===name&&data.versions,"Wrong package identity");
 cache.set(name,data.versions);return data.versions;
}
function ranges(m){return ["dependencies","optionalDependencies","peerDependencies"].filter(k=>typeof m[k]?.ws==="string").map(k=>({group:k,range:m[k].ws}))}
async function inspect(directory,selector,entry){
 const [name,range]=split(selector);
 const known=ranges(entry);
 if(!known.some(x=>semver.validRange(x.range)&&!semver.satisfies(target,x.range)))return null;
 const base={directory,parent_selector:selector,parent_package:name,installed_version:entry.version,ws_ranges:known};
 if(!semver.valid(entry.version)||!semver.validRange(range))return {...base,disposition:"NON_SEMVER_PARENT_REQUIRES_REVIEW"};
 const versions=await releases(name);
 const candidates=Object.values(versions).filter(m=>m.name===name&&!m.deprecated&&semver.valid(m.version)&&!semver.prerelease(m.version)&&semver.gt(m.version,entry.version)&&semver.major(m.version)===semver.major(entry.version)&&semver.satisfies(m.version,range)&&ranges(m).length&&ranges(m).every(x=>semver.validRange(x.range)&&semver.satisfies(target,x.range))).sort((a,b)=>semver.compare(a.version,b.version));
 const m=candidates[0];
 if(!m)return {...base,disposition:"NO_COMPATIBLE_PARENT_RELEASE_IN_DECLARED_RANGE"};
 const d=m.dist||{},u=new URL(d.tarball);
 requireOk(u.origin==="https://registry.npmjs.org"&&!u.search&&!u.hash&&!u.username&&!u.password&&/^sha512-[A-Za-z0-9+/=]+$/.test(d.integrity)&&/^[a-f0-9]{40}$/.test(d.shasum),"Unbound archive");
 const response=await fetch(u,{redirect:"error",signal:AbortSignal.timeout(120000)});
 requireOk(response.ok&&response.body,"Parent archive unavailable");
 const sha512=crypto.createHash("sha512"),sha1=crypto.createHash("sha1");let n=0;
 for await(const chunk of response.body){n+=chunk.length;requireOk(n<=64*1024*1024,"Oversized archive");sha512.update(chunk);sha1.update(chunk)}
 requireOk("sha512-"+sha512.digest("base64")===d.integrity&&sha1.digest("hex")===d.shasum,"Archive integrity mismatch");
 return {...base,disposition:"COMPATIBLE_PARENT_CANDIDATE_NOT_YET_BUILT",target_version:m.version,target_ws_ranges:ranges(m),integrity:d.integrity,archive_bytes:n};
}
async function main(){
 const report=JSON.parse(fs.readFileSync(path.join(root,"security-overlay.json"),"utf8"));
 requireOk(report.release_authorized===false&&report.lock_resolution==="PASS"&&report.unresolved.length===7&&report.unresolved.every(x=>x.name==="ws"&&x.to===target),"Unexpected preserved baseline");
 const rows=[],roots=[];
 for(let i=0;i<dirs.length;i++){
  const dir=dirs[i];
  const p=lock.parse(fs.readFileSync(path.join(root,"derived-yarn-"+i+".lock"),"utf8"));
  requireOk(p.type==="success","Invalid preserved lock");
  const manifest=JSON.parse(fs.readFileSync(path.join(root,"derived-package-"+i+".json"),"utf8"));
  for(const group of ["dependencies","devDependencies","optionalDependencies","peerDependencies"]){
    const range=manifest[group]?.ws;
    if(typeof range==="string"&&(!semver.validRange(range)||!semver.satisfies(target,range)))roots.push({directory:dir,group,range});
  }
  for(const [selector,entry] of Object.entries(p.object)){
   const result=await inspect(dir,selector,entry);
   if(result)rows.push(result);
  }
 }
 requireOk(rows.length+roots.length>0,"Unresolved parent graph not recovered");
 const result={classification:"SCOPED_WS_PARENT_COMPATIBILITY_REVIEW",source_run:49866416669,source_artifact:17032597235,ws_target:target,parents:rows,root_constraints:roots,compatible_candidates:rows.filter(r=>r.disposition.startsWith("COMPATIBLE")).length,unresolved_parents:rows.filter(r=>!r.disposition.startsWith("COMPATIBLE")).length,full_build:"NOT_RUN",release_authorized:false};
 fs.writeFileSync(out,JSON.stringify(result,null,2)+"\n");console.log(JSON.stringify(result));
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
