#!/bin/bash
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ] && [ "$(id -u)" = 0 ]
repo=$(pwd)
src=/home/frappe/frappe-bench/apps/frappe
out="$repo/node-remediation-evidence"; mkdir -p "$out"
printf '%s  %s\n' 4e18dc5d97bf61b71eac1959d4c8bf26b8a1a5255a4f3f075e914963b29881d5 "$src/package.json" 904abe364f1ab34094f8cf93131deed75404794809a6922bf5ddd1a88a1b8507 "$src/yarn.lock" | sha256sum -c -
runtime=/home/frappe/.nvm/versions/node/v24.24.0/bin
test -x "$runtime/node";test -x "$runtime/yarn"
uid=$(id -u frappe);gid=$(id -g frappe)
test "$uid" != 0
if [ "$gid" = 0 ];then groupadd --system lifeline_node_candidate;gid=$(getent group lifeline_node_candidate|cut -d: -f3);fi
test "$gid" != 0
tmp=$(mktemp -d /tmp/lifeline-node.XXXXXXXX);trap 'rm -rf "$tmp"' EXIT
cp "$src/package.json" "$src/yarn.lock" "$tmp/"
cp "$repo/ci/node_css_module_probe.cjs" "$tmp/"
mkdir "$tmp/cache";chown -R "$uid:$gid" "$tmp"
as_app(){ setpriv --reuid="$uid" --regid="$gid" --clear-groups --no-new-privs env -i HOME="$tmp" PATH="$runtime:/usr/bin:/bin" YARN_CACHE_FOLDER="$tmp/cache" "$@"; }
as_app node --version | tee "$out/node-version.txt"
as_app yarn --version | tee "$out/yarn-version.txt"
as_app node "$tmp/node_css_module_probe.cjs" "$src" | tee "$out/baseline.json"
python3 - "$tmp/package.json" <<'PY'
import pathlib,json,sys
p=pathlib.Path(sys.argv[1]);d=json.loads(p.read_text())
r=d.setdefault("resolutions",{})
for name,version in {"**/postcss-modules-sync/generic-names":"4.0.0","**/generic-names/loader-utils":"3.3.1"}.items():
    if name in r and r[name]!=version:raise ValueError("Existing conflicting resolution")
    r[name]=version
p.write_text(json.dumps(d,indent=2)+"\n")
PY
chown "$uid:$gid" "$tmp/package.json"
cd "$tmp"
# Only dependency acquisition; lifecycle scripts disabled. No credentials or customer data.
as_app yarn install --ignore-scripts --non-interactive --registry https://registry.npmjs.org | tee "$out/yarn-install.log"
cp package.json yarn.lock "$out/"
python3 - "$tmp" "$out" <<'PY'
import pathlib,json,sys
root,out=map(pathlib.Path,sys.argv[1:]);rows=[]
for p in (root/"node_modules").rglob("loader-utils/package.json"):
    if p.is_file() and p.resolve().is_relative_to(root.resolve()):
        d=json.loads(p.read_text())
        if d.get("name")=="loader-utils":rows.append({"path":str(p.relative_to(root)),"version":d["version"]})
if not rows or any(r["version"]!="3.3.1" for r in rows):raise ValueError("Unresolved or unexpected loader-utils inventory: "+str(rows))
(out/"installed-loader-utils.json").write_text(json.dumps(rows,indent=2))
PY
unshare --net -- setpriv --reuid="$uid" --regid="$gid" --clear-groups --no-new-privs env -i HOME="$tmp" PATH="$runtime:/usr/bin:/bin" node "$tmp/node_css_module_probe.cjs" "$tmp" candidate | tee "$out/candidate.json"
python3 - "$out" <<'PY'
import json,pathlib,sys
out=pathlib.Path(sys.argv[1]);baseline=json.loads((out/"baseline.json").read_text());candidate=json.loads((out/"candidate.json").read_text())
if baseline["fixtures"]!=candidate["fixtures"]:raise ValueError("Fixture mismatch")
matches=[name for name,values in candidate["variants"].items() if values==baseline["variants"]["default"]]
report={"classification":"CSS_HASH_COMPATIBILITY_DIAGNOSTIC","exact_matching_patterns":matches,"default_pattern_compatible":"default" in matches,"full_asset_rebuild":"NOT_RUN","release_authorized":False}
(out/"hash-compatibility.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report))
if "default" not in matches:raise ValueError("Default CSS naming remains incompatible; explicit variants are diagnostic only")
PY
printf '%s\n' '{"classification":"SCOPED_NODE_DEPENDENCY_COMPATIBILITY","full_asset_rebuild":"NOT_RUN","independent_scanners":"NOT_RUN","release_authorized":false}' > "$out/scope.json"
