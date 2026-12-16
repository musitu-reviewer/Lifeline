// Verify actual Node resolution of declared dependencies, without executing package code.
const fs=require("node:fs"),path=require("node:path"),{createRequire}=require("node:module");
const root="/opt/node/lib/node_modules/npm";
const semver=require(root+"/node_modules/semver");
const read=p=>JSON.parse(fs.readFileSync(p,"utf8"));
const out=[]; const seen=new Set();
function visit(dir){
 const real=fs.realpathSync(dir); if(seen.has(real))return; seen.add(real);
 if(!real.startsWith(root+"/")&&real!==root)throw Error("Package escapes npm tree");
 const file=path.join(dir,"package.json"); if(!fs.existsSync(file))return;
 const pkg=read(file); const req=createRequire(file);
 for(const group of ["dependencies","optionalDependencies","peerDependencies"]){
  if(!Object.hasOwn(pkg[group]||{},"tar"))continue;
  const range=pkg[group].tar; const resolved=req.resolve("tar/package.json");
  const version=read(resolved).version;
  if(!semver.validRange(range)||!semver.satisfies(version,range))throw Error("Tar consumer range mismatch: "+pkg.name);
  out.push({consumer:path.relative(root,dir)||".",name:pkg.name,group,range,resolved:path.relative(root,resolved),version});
 }
 const nm=path.join(dir,"node_modules");if(!fs.existsSync(nm))return;
 for(const name of fs.readdirSync(nm).sort()){
  if(name.startsWith("."))continue;
  const p=path.join(nm,name);
  if(!fs.statSync(p).isDirectory())continue;
  if(name.startsWith("@")){for(const child of fs.readdirSync(p).sort())visit(path.join(p,child))}
  else visit(p);
 }
}
visit(root);
if(!out.length||!out.some(x=>x.consumer==="."))throw Error("npm Tar declaration not found");
console.log(JSON.stringify(out));
