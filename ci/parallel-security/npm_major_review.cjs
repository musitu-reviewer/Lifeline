// Public registry compatibility inspection only; no installs or lifecycle execution.
const fs=require("node:fs"),crypto=require("node:crypto"),semver=require("/opt/node/lib/node_modules/npm/node_modules/semver");
const out=process.argv[2];const need=(v,m)=>{if(!v)throw Error(m)};
async function metadata(url,limit=32*1024*1024){const r=await fetch(url,{redirect:"error",signal:AbortSignal.timeout(60000)});need(r.ok,"Registry metadata unavailable");const b=Buffer.from(await r.arrayBuffer());need(b.length<=limit,"Registry metadata bound");return JSON.parse(b)}
async function main(){
 const npm=await metadata("https://registry.npmjs.org/npm");
 const tar=await metadata("https://registry.npmjs.org/tar");
 const base=JSON.parse(fs.readFileSync("/opt/node/lib/node_modules/npm/package.json","utf8"));
 const floor="8.0.2";
 const targets=Object.keys(tar.versions).filter(v=>semver.valid(v)&&!semver.prerelease(v)&&semver.gte(v,floor)).sort(semver.rcompare);
 const candidates=Object.values(npm.versions).filter(m=>semver.valid(m.version)&&!semver.prerelease(m.version)&&semver.gte(m.version,base.version)).sort((a,b)=>semver.rcompare(a.version,b.version));
 const rows=[];
 for(const m of candidates.slice(0,40)){
  const range=m.dependencies?.tar||null;
  const nodeRange=m.engines?.node||null;
  const compatible=!!nodeRange&&semver.validRange(nodeRange)&&semver.satisfies(process.version,nodeRange);
  const available=range&&semver.validRange(range)?targets.filter(v=>semver.satisfies(v,range)): [];
  rows.push({npm:m.version,tar_range:range,node_range:nodeRange,node_compatible:compatible,patched_tar_candidates:available.slice(0,8),deprecated:!!m.deprecated});
 }
 const report={classification:"SCOPED_NPM_MAJOR_TAR_COMPATIBILITY_REVIEW",node:process.version,baseline_npm:base.version,baseline_tar_range:base.dependencies.tar,minimum_fixed_tar:floor,available_fixed_tar_versions:targets.slice(0,12),candidates:rows,compatible_candidates:rows.filter(x=>x.node_compatible&&!x.deprecated&&x.patched_tar_candidates.length),release_authorized:false};
 fs.writeFileSync(out,JSON.stringify(report,null,2)+"\n");console.log(JSON.stringify(report))
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
