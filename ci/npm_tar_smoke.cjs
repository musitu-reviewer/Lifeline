// Ordinary archive and offline npm operations only; no exploit reproduction.
const fs=require("node:fs"),path=require("node:path"),cp=require("node:child_process");
const npm="/opt/node/lib/node_modules/npm";
const info=JSON.parse(fs.readFileSync("/opt/node-provenance/npm-tar-candidate.json","utf8"));
const semver=require(npm+"/node_modules/semver");
const p=JSON.parse(fs.readFileSync(npm+"/package.json","utf8"));
const tar=require(npm+"/node_modules/tar");
const installed=JSON.parse(fs.readFileSync(npm+"/node_modules/tar/package.json","utf8"));
const check=(v,m)=>{if(!v)throw Error(m)};
check(process.getuid()!==0,"Nonroot test required");
check(p.version===info.candidate_npm&&semver.satisfies(process.version,p.engines.node),"npm identity or engine");
check(info.candidate_tar.some(r=>r.path==="package/node_modules/tar/package.json"&&r.version===installed.version),"Tar identity");
check(semver.satisfies(installed.version,p.dependencies.tar)&&semver.satisfies(installed.version,">=7.5.24 <8 || >=8.0.2 <9"),"Tar compatibility");
const work=fs.mkdtempSync("/tmp/lifeline-tar-");
try{
 const src=path.join(work,"src"),dst=path.join(work,"dst");fs.mkdirSync(src);fs.mkdirSync(dst);
 fs.writeFileSync(path.join(src,"sample.txt"),"LIFELINE archive qualification\n");
 const archive=path.join(work,"sample.tgz");tar.c({gzip:true,sync:true,file:archive,cwd:src},["sample.txt"]);
 tar.x({sync:true,file:archive,cwd:dst,strict:true});
 check(fs.readFileSync(path.join(dst,"sample.txt"),"utf8")===fs.readFileSync(path.join(src,"sample.txt"),"utf8"),"Roundtrip mismatch");
 fs.writeFileSync(path.join(src,"package.json"),JSON.stringify({name:"lifeline-offline-tar-fixture",version:"1.0.0"}));
 const env={...process.env,HOME:work,npm_config_cache:path.join(work,"cache"),npm_config_offline:"true",npm_config_audit:"false",npm_config_fund:"false",npm_config_update_notifier:"false"};
 const run=(cmd,args,cwd)=>cp.execFileSync(cmd,args,{cwd,env,encoding:"utf8",timeout:60000}).trim();
 check(run("/opt/node/bin/npm",["--version"],src)===p.version,"npm CLI mismatch");
 check(run("/opt/node/bin/yarn",["--version"],src)==="1.22.22","Yarn regression");
 const packed=JSON.parse(run("/opt/node/bin/npm",["pack","--offline","--ignore-scripts","--json"],src));
 check(packed.length===1&&packed[0].name==="lifeline-offline-tar-fixture","npm pack mismatch");
 fs.writeFileSync(path.join(dst,"package.json"),JSON.stringify({name:"lifeline-offline-install",version:"1.0.0",private:true}));
 run("/opt/node/bin/npm",["install","--offline","--ignore-scripts","--no-audit","--no-fund",path.join(src,packed[0].filename)],dst);
 check(fs.readFileSync(path.join(dst,"node_modules/lifeline-offline-tar-fixture/sample.txt"),"utf8")===fs.readFileSync(path.join(src,"sample.txt"),"utf8"),"Offline npm install mismatch");
 console.log(JSON.stringify({classification:"SCOPED_NPM_TAR_RUNTIME_SMOKE",npm:p.version,tar:installed.version,node:process.version,archive_roundtrip:"PASS",offline_npm_pack_install:"PASS",yarn:"PASS",release_authorized:false}));
}finally{fs.rmSync(work,{recursive:true,force:true})}
