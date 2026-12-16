// Ordinary nonroot offline application-runtime and Yarn operations.
const fs=require("node:fs"),path=require("node:path"),cp=require("node:child_process");
const check=(x,m)=>{if(!x)throw Error(m)};
check(process.getuid()!==0,"nonroot required");
check(!fs.existsSync("/opt/node/lib/node_modules/npm")&&!fs.existsSync("/opt/node/bin/npm")&&!fs.existsSync("/opt/node/bin/npx"),"Unexpected runtime build tool");
const work=fs.mkdtempSync("/tmp/lifeline-runtime-node-");
try{
 const lib=path.join(work,"lib"),app=path.join(work,"app");fs.mkdirSync(lib);fs.mkdirSync(app);
 fs.writeFileSync(path.join(lib,"package.json"),JSON.stringify({name:"lifeline-local-runtime-fixture",version:"1.0.0",main:"index.js"}));
 fs.writeFileSync(path.join(lib,"index.js"),"module.exports = 1500;");
 fs.writeFileSync(path.join(app,"package.json"),JSON.stringify({name:"lifeline-runtime-fixture",version:"1.0.0",private:true,dependencies:{"lifeline-local-runtime-fixture":"file:"+lib}}));
 const env={...process.env,HOME:work,YARN_CACHE_FOLDER:path.join(work,"cache")};
 const run=(cmd,args)=>cp.execFileSync(cmd,args,{cwd:app,env,encoding:"utf8",timeout:60000}).trim();
 check(run("/opt/node/bin/yarn",["--version"])==="1.22.22","Yarn version");
 run("/opt/node/bin/yarn",["install","--offline","--ignore-scripts","--non-interactive"]);
 run("/opt/node/bin/yarn",["install","--offline","--frozen-lockfile","--ignore-scripts","--non-interactive"]);
 check(run("/opt/node/bin/node",["-e","console.log(require('lifeline-local-runtime-fixture'))"])==="1500","Runtime module resolution");
 console.log(JSON.stringify({classification:"SCOPED_BUILD_RUNTIME_SEPARATION_PROBE",node:process.version,yarn:"1.22.22",offline_frozen_install:"PASS",runtime_module_resolution:"PASS",npm_in_runtime:false,full_native_runtime:"NOT_RUN",release_authorized:false}));
}finally{fs.rmSync(work,{recursive:true,force:true})}
