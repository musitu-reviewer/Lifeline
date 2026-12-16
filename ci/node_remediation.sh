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
# Explicitly separate this candidate from the failed legacy exact-name gate.
# All affected assets must be rebuilt in one disposable bench. No mixing old
# generated CSS with the replacement JS. Never run this against a live site.
bench=/home/frappe/frappe-bench
[ ! -e "$bench/sites/lifeline-v4.test" ]
[ ! -e "$bench/sites/site1.local" ]
python3 - "$bench" <<'PY'
import pathlib,sys
root=pathlib.Path(sys.argv[1])/"sites"
if any(p.is_file() for p in root.glob("*/site_config.json")):raise ValueError("Refusing any existing site")
PY
test -f "$bench/assets/assets.json"
cp "$bench/assets/assets.json" "$out/original-assets.json"
sha256sum "$out/original-assets.json" > "$out/original-assets.sha256"
# Complete the exact generated dependency installation using cached bytes.
# Build lifecycle hooks run without network, under the restricted app identity.
unshare --net -- setpriv --reuid="$uid" --regid="$gid" --clear-groups --no-new-privs env -i HOME="$tmp" PATH="$runtime:/usr/bin:/bin" YARN_CACHE_FOLDER="$tmp/cache" yarn install --offline --frozen-lockfile --non-interactive | tee "$out/offline-dependency-build.log"
cmp package.json "$out/package.json"
cmp yarn.lock "$out/yarn.lock"
# Preserve old manifests and output directories in temporary storage, not
# the served assets. Replace only generated paths inside this disposable bench.
cd "$bench"
mv "$src/node_modules" "$tmp/publisher-node_modules"
mv "$tmp/node_modules" "$src/node_modules"
install -m 0644 "$tmp/package.json" "$src/package.json"
install -m 0644 "$tmp/yarn.lock" "$src/yarn.lock"
chown "$uid:$gid" "$src/package.json" "$src/yarn.lock"
for app in frappe erpnext; do
  path="$bench/apps/$app/$app/public/dist"
  if [ -e "$path" ] || [ -L "$path" ]; then
    mv "$path" "$tmp/original-$app-dist"
  fi
done
if [ -e "$bench/sites/assets" ] || [ -L "$bench/sites/assets" ]; then
  mv "$bench/sites/assets" "$tmp/original-sites-assets"
fi
mkdir "$bench/sites/assets";chown "$uid:$gid" "$bench/sites/assets"
# Studio's actual frontend imports a numeric socketio_port at build time.
# Set only this nonsecret synthetic bench value; no network service is opened.
setpriv --reuid="$uid" --regid="$gid" --clear-groups --no-new-privs env -i HOME=/home/frappe USER=frappe LOGNAME=frappe PATH="$runtime:/home/frappe/.local/bin:/usr/local/bin:/usr/bin:/bin" bench set-config -g -p socketio_port 9000
python3 - "$bench/sites/common_site_config.json" <<'PY'
import json,pathlib,sys
cfg=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert type(cfg.get("socketio_port")) is int and cfg["socketio_port"]==9000
PY

# Actual native Frappe asset build: same source, replacement dependency set,
# complete coordinated production-mode Frappe and ERPNext rebuild.
unshare --net -- setpriv --reuid="$uid" --regid="$gid" --clear-groups --no-new-privs env -i HOME=/home/frappe USER=frappe LOGNAME=frappe PATH="$runtime:/home/frappe/.local/bin:/usr/local/bin:/usr/bin:/bin" CI=true CI_PROJECT_ID=90373863 bench build --production --apps frappe,erpnext | tee "$out/production-build.log"
python3 "$repo/ci/verify_coordinated_assets.py" "$bench" "$out"
