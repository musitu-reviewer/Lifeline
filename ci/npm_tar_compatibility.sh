#!/bin/bash
# Bounded offline package manager fixture; no customer data or packages.
set -euo pipefail
test "$(id -u)" != 0
export HOME=/work PATH=/work/node/bin:/usr/bin:/bin npm_config_cache=/work/npm-fixture-cache npm_config_offline=true npm_config_audit=false npm_config_fund=false npm_config_update_notifier=false
npm=/work/node/lib/node_modules/npm/bin/npm-cli.js
node=/work/node/bin/node
"$node" "$npm" --version | grep -Fx 11.21.3
"$node" - <<'JS'
const assert=require("node:assert/strict");
const p="/work/node/lib/node_modules/npm";
const manifest=require(p+"/package.json");
const tar=require(p+"/node_modules/tar/package.json");
const semver=require(p+"/node_modules/semver");
assert.equal(tar.version,"7.5.24");
assert(semver.satisfies(tar.version,manifest.dependencies.tar));
for(const [name,range] of Object.entries(tar.dependencies)){
  const m=require(p+"/node_modules/"+name+"/package.json");
  assert(semver.satisfies(m.version,range),name);
}
JS
mkdir /work/npm-fixture /work/npm-install-target
cd /work/npm-fixture
printf '%s\n' '{"name":"lifeline-synthetic-local-fixture","version":"1.0.0","main":"index.js"}' > package.json
printf '%s\n' 'module.exports = 1500;' > index.js
"$node" "$npm" pack --offline --ignore-scripts --json > /work/npm-tar-evidence/pack.json
test -s lifeline-synthetic-local-fixture-1.0.0.tgz
cd /work/npm-install-target
printf '%s\n' '{"name":"lifeline-synthetic-target","version":"1.0.0","private":true}' > package.json
"$node" "$npm" install --offline --ignore-scripts --no-audit --no-fund /work/npm-fixture/lifeline-synthetic-local-fixture-1.0.0.tgz
"$node" -e 'if(require("lifeline-synthetic-local-fixture")!==1500)process.exit(1)'
printf '%s\n' '{"classification":"SCOPED_NPM_OFFLINE_PACK_INSTALL","npm":"11.21.3","tar":"7.5.24","dependency_ranges":"PASS","local_pack_install":"PASS","release_authorized":false}' > /work/npm-tar-evidence/compatibility.json
