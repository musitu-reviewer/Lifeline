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
 const manifest=JSON.parse(fs.readFileSync(path.join(root,"package.json"),"utf8")),entries=read();
 need(manifest.dependencies["frappe-react-sdk"]==="file:./lifeline-sdk-source/package","Explicit downstream candidate required");
 const pkg=JSON.parse(fs.readFileSync(path.join(root,"lifeline-sdk-source/package/package.json"),"utf8"));
 need(pkg.name==="frappe-react-sdk"&&pkg.version==="1.17.1-lifeline.1"&&pkg.dependencies["socket.io-client"]==="4.8.4","Wrong candidate source");
 const approved={};
 for(const [name,v] of [["socket.io-client","4.8.4"],["engine.io-client","6.6.9"],["ws","8.23.3"]])approved[name]=await metadata(name,v);
 const chain=["socket.io-client","engine.io-client","ws"],edges={};
 for(let i=0;i<chain.length;i++){
  const name=chain[i],range=i===0?pkg.dependencies[name]:approved[chain[i-1]].entry.dependencies?.[name],candidate=approved[name];
  need(semver.validRange(range)&&semver.satisfies(candidate.version,range),"Parent range rejects "+name);
  const key=name+"@"+range;entries[key]=candidate.entry;edges[name]={key,range,version:candidate.version,integrity:candidate.entry.integrity};
 }
 fs.writeFileSync(path.join(root,"yarn.lock"),lock.stringify(entries));
 const report={classification:"SCOPED_DOWNSTREAM_BANKING_REGISTRY_CHAIN",edges,approved,release_authorized:false};
 fs.writeFileSync(path.join(out,"banking-downstream-chain-plan.json"),JSON.stringify(report,null,2)+"\n");console.log(JSON.stringify(report));
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
