const assert=require("node:assert/strict");
const esbuild=require(process.argv[2]);
(async()=>{
  assert.equal(esbuild.version,"0.14.54");
  const result=await esbuild.transform("export const amount = (x:number):number => x*100;",{loader:"ts",format:"esm",minify:true,sourcemap:true,sourcefile:"fixture.ts"});
  const bundled=await esbuild.build({stdin:{contents:"const amount=15; console.log(amount*100)",sourcefile:"fixture.js"},bundle:true,write:false,minify:true,metafile:true,platform:"browser"});
  assert.equal(bundled.outputFiles.length,1);
  console.log(JSON.stringify({transform:{code:result.code,map:result.map},build:bundled.outputFiles[0].text}));
  if(typeof esbuild.stop==="function")esbuild.stop();
})().catch(e=>{console.error(e);process.exitCode=1});
