// Compare original CSS naming across paths and class names. Hashes here
// are non-security stylesheet identifiers, never integrity or credential hashes.
const assert=require('node:assert/strict');
const path=require('node:path');
const {createRequire}=require('node:module');
const root=path.resolve(process.argv[2]), mode=process.argv[3]||'baseline';
const req=createRequire(path.join(root,'package.json'));
const compilerReq=createRequire(req.resolve('@vue/component-compiler'));
const postcssReq=createRequire(compilerReq.resolve('postcss-modules-sync'));
const generic=postcssReq('generic-names');
const fixtures=[['LifelineSynthetic.vue','amount'],['LifelineSynthetic.vue','paid'],['nested/Shift.vue','cash'],['nested/Shift.vue','balance'],['nested/Invoice.vue','amount'],['other/Invoice.vue','amount']];
const patterns={'default':'[name]__[local]___[hash:base64:5]',md5:'[name]__[local]___[md5:hash:base64:5]',md4:'[name]__[local]___[md4:hash:base64:5]'};
const variants={};
for(const [key,pattern] of Object.entries(patterns)){
  if(mode==='baseline'&&key!=='default')continue;
  try{
    const make=generic(pattern,{context:root});
    const values=fixtures.map(([file,local])=>{const result=make(local,path.join(root,file));assert.equal(result,make(local,path.join(root,file)));return result;});
    assert.equal(new Set(values).size,values.length);
    variants[key]=values;
  }catch(e){variants[key]={unavailable:e.constructor.name};}
}
assert(Array.isArray(variants.default));
console.log(JSON.stringify({classification:'CSS_NAMING_HASH_COMPATIBILITY_PROBE',mode,fixtures,variants,full_vue_compilation:'NOT_RUN',release_authorized:false}));
