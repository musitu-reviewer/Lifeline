#!/bin/bash
set -euo pipefail
test "$(id -u)" != 0
export HOME=/work PATH=/work/node/bin:/usr/bin:/bin npm_config_cache=/work/npm-fixture-cache npm_config_offline=true npm_config_audit=false npm_config_fund=false npm_config_update_notifier=false
npm=/work/node/lib/node_modules/npm/bin/npm-cli.js
node=/work/node/bin/node
"$node" - <<'JS'
const assert=require("node:assert/strict"),fs=require("node:fs");
const p="/work/node/lib/node_modules/npm";
const candidate=JSON.parse(fs.readFileSync("/work/npm-tar-evidence/replacement.json","utf8"));
const manifest=require(p+"/package.json"),tar=require(p+"/node_modules/tar/package.json"),semver=require(p+"/node_modules/semver");
assert.equal(manifest.version,candidate.npm);
assert.equal(tar.version,candidate.tar);
assert(semver.satisfies(tar.version,manifest.dependencies.tar));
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
printf '%s\n' '{"classification":"SCOPED_OFFICIAL_NPM_OFFLINE_PACK_INSTALL","dependency_ranges":"PASS","local_pack_install":"PASS","release_authorized":false}' > /work/npm-tar-evidence/compatibility.json
