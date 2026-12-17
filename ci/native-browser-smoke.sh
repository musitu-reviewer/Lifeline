#!/bin/bash
# Run only inside a disposable, digest-locked CI container with no live data.
set -euo pipefail
umask 077
python3 ci/github_browser_context.py
[ "$(id -u)" = 0 ]
runtime_mode="${LIFELINE_RUNTIME_MODE:-publisher}"
bench_dir=/home/frappe/frappe-bench
app_user=frappe
app_home=/home/frappe
if [ "$runtime_mode" = ubuntu-combined ]; then
  test "${LIFELINE_BROWSER_MODE:-container}" = host
  bench_dir=/work/bench
  app_user=lifeline
  app_home=/home/lifeline
  test "$(readlink -f "$bench_dir/env")" = /work/qualified-venv
fi
[ -d "$bench_dir/apps/frappe" ] && [ -d "$bench_dir/apps/erpnext" ]
[ -x "$bench_dir/env/bin/python" ]
[ ! -e "$bench_dir/sites/lifeline-v4.test" ]
[ ! -e "$bench_dir/apps/lifeline_hospitality" ]
repo=$(pwd)
out="$repo/native-evidence"; mkdir -p "$out"
export DEBIAN_FRONTEND=noninteractive
if [ "$runtime_mode" = publisher ]; then
apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false update
if [ ! -e /usr/sbin/policy-rc.d ]; then printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d; chmod 755 /usr/sbin/policy-rc.d; fi
apt-get -y --no-remove --no-install-recommends install mariadb-server redis-server ca-certificates util-linux procps
else
  for executable in mariadb-install-db mariadbd mariadb mariadb-admin redis-server redis-cli setpriv pgrep openssl; do command -v "$executable"; done
  test -x /work/bench-venv/bin/bench
fi
if pgrep -x mariadbd || pgrep -x redis-server; then echo "Unexpected pre-existing database/cache service" >&2; exit 1; fi
# This is an isolated historical native baseline, not the Ubuntu security candidate.
# All listeners bind to loopback; no shared database or production credentials.
tmp=$(mktemp -d /tmp/lifeline-native.XXXXXXXX)
cleanup() {
  if [ -n "${due_trigger_pid:-}" ]; then kill "$due_trigger_pid" 2>/dev/null || true; wait "$due_trigger_pid" 2>/dev/null || true; fi
  if [ -n "${rq_worker_pid:-}" ]; then kill "$rq_worker_pid" 2>/dev/null || true; wait "$rq_worker_pid" 2>/dev/null || true; fi
  if [ -n "${web_pid:-}" ]; then kill "$web_pid" 2>/dev/null || true; wait "$web_pid" 2>/dev/null || true; fi
  if [ -n "${redis_pid:-}" ]; then kill "$redis_pid" 2>/dev/null || true; fi
  if [ -n "${db_pid:-}" ]; then kill "$db_pid" 2>/dev/null || true; wait "$db_pid" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
trap 'printf "Native fixture failed at script line %s (exit %s)\\n" "$LINENO" "$?" >&2' ERR
set -E
chmod 755 "$tmp"
mkdir "$tmp/db"; chown mysql:mysql "$tmp/db"
# Use a dedicated fresh data directory, not system service data.
mariadb-install-db --no-defaults --user=mysql --datadir="$tmp/db" --auth-root-authentication-method=socket --skip-test-db > "$tmp/db-init.log" 2>&1
mariadbd --no-defaults --user=mysql --datadir="$tmp/db" --bind-address=127.0.0.1 --port=13306 --socket="$tmp/db/mysql.sock" --pid-file="$tmp/db/mysql.pid" --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --skip-name-resolve > "$tmp/db.log" 2>&1 & db_pid=$!
for _ in $(seq 1 60); do mariadb-admin --no-defaults --socket="$tmp/db/mysql.sock" -u root ping --silent >/dev/null 2>&1 && break; sleep 1; done
mariadb-admin --no-defaults --socket="$tmp/db/mysql.sock" -u root ping --silent
redis-server --bind 127.0.0.1 --port 16379 --save '' --appendonly no --protected-mode yes > "$tmp/redis.log" 2>&1 & redis_pid=$!
for _ in $(seq 1 30); do redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG && break; sleep 1; done
redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG
# Random, disposable secrets. No set -x, no secret artifact and no live payments.
db_admin=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
site_admin=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
printf "CREATE USER 'lifeline_fixture_admin'@'127.0.0.1' IDENTIFIED BY '%s'; GRANT ALL PRIVILEGES ON *.* TO 'lifeline_fixture_admin'@'127.0.0.1' WITH GRANT OPTION;\n" "$db_admin" | mariadb --no-defaults --socket="$tmp/db/mysql.sock" -u root
mariadb --version > "$out/mariadb-version.txt"
redis-server --version > "$out/redis-version.txt"
cp -a "$repo/lifeline_hospitality" "$bench_dir/apps/lifeline_hospitality"
# Publisher images need not create a same-name Unix group. Preserve the actual app user identity.
frappe_uid=$(id -u "$app_user")
frappe_gid=$(id -g "$app_user")
printf 'Publisher application identity: uid=%s gid=%s\n' "$frappe_uid" "$frappe_gid" | tee "$out/application-identity.txt"
[ "$frappe_uid" -ne 0 ] || { echo 'Refusing root application UID' >&2; exit 1; }
# Publisher images may have a nonroot UID with primary group 0.
# Drop privileges explicitly for every app process, without a recursive
# usermod of the large publisher home directory or retaining root groups.
if [ "$frappe_gid" -eq 0 ]; then
  test "$runtime_mode" = publisher
  groupadd --system lifeline_fixture_app
  frappe_gid=$(getent group lifeline_fixture_app | cut -d: -f3)
fi
[ "$frappe_gid" -ne 0 ] || { echo 'Refusing root primary group' >&2; exit 1; }
# The pinned publisher may install Node under its NVM tree, outside
# the system PATH. Discover the actual executable rather than downloading
# another runtime or guessing a version. Fail if distinct candidates exist.
publisher_node_dir=""
node_candidates=(/home/frappe/.nvm/versions/node/*/bin /usr/local/bin /usr/bin)
if [ "$runtime_mode" = ubuntu-combined ]; then node_candidates=(/opt/node/bin); fi
for candidate in "${node_candidates[@]}"; do
  [ -x "$candidate/node" ] || continue
  if [ -n "$publisher_node_dir" ]; then
    [ "$(readlink -f "$publisher_node_dir/node")" = "$(readlink -f "$candidate/node")" ] || { echo 'Ambiguous publisher Node installations' >&2; exit 1; }
  else
    publisher_node_dir="$candidate"
  fi
done
[ -n "$publisher_node_dir" ] || { echo 'Publisher Node executable absent from approved locations' >&2; exit 1; }
app_path="$publisher_node_dir:/home/frappe/.local/bin:/usr/local/bin:/usr/bin:/bin"
if [ "$runtime_mode" = ubuntu-combined ]; then
  app_path="$publisher_node_dir:/work/bench-venv/bin:/work/qualified-venv/bin:/usr/local/bin:/usr/bin:/bin"
  chown -R "$frappe_uid:$frappe_gid" "$bench_dir/sites"
fi
as_frappe() {
  setpriv --reuid="$frappe_uid" --regid="$frappe_gid" --clear-groups --no-new-privs env HOME="$app_home" USER="$app_user" LOGNAME="$app_user" PATH="$app_path" "$@"
}
[ "$(as_frappe id -u)" = "$frappe_uid" ]
[ "$(as_frappe id -g)" = "$frappe_gid" ]
[ "$(as_frappe id -G)" = "$frappe_gid" ]
# Runtime discovery must use the readable actual bench directory, not a
# root-only staging directory. The staged tracked source remains read-only.
cd "$bench_dir"
# Detect staging-permission errors before Yarn attempts ancestor config discovery.
as_frappe test -x "$repo"
if [ -e "$repo/.yarnrc" ]; then as_frappe test -r "$repo/.yarnrc"; fi
# Runtime discovery must succeed as the same restricted account used by Bench.
as_frappe sh -c 'command -v node && command -v yarn' | tee "$out/publisher-runtime-paths.txt"
as_frappe node --version | tee "$out/publisher-node-version.txt"
as_frappe yarn --version | tee "$out/publisher-yarn-version.txt"
chown -R "$frappe_uid:$frappe_gid" "$bench_dir/apps/lifeline_hospitality"
as_frappe test -r "$bench_dir/apps/lifeline_hospitality/pyproject.toml" || { echo 'Application account cannot read recovered package' >&2; exit 1; }
as_frappe id | tee -a "$out/application-identity.txt"
echo 'Application ownership and readability verified'
cp "$repo/ci/native_fixture.py" "$tmp/native_fixture.py"; chmod 644 "$tmp/native_fixture.py"
cp "$repo/ci/github_browser_context.py" "$tmp/github_browser_context.py"; chmod 644 "$tmp/github_browser_context.py"
cd "$bench_dir"
if [ "$runtime_mode" = publisher ]; then
as_frappe bench version | tee "$out/bench-version.txt"
grep -E '^erpnext[[:space:]]+16\.63\.0([[:space:]]|$)' "$out/bench-version.txt"
grep -E '^frappe[[:space:]]+16\.65\.0([[:space:]]|$)' "$out/bench-version.txt"
# Publisher dependency inventory is preserved by the separate native financial job.

# The publisher venv intentionally lacks setuptools. Build a local wheel with
# signed Debian build tools in a separate environment, preserving the app venv.
apt-get -y --no-remove --no-install-recommends install python3-setuptools python3-wheel python3-pip
/usr/bin/python3 -c 'import setuptools, wheel; print("setuptools",setuptools.__version__,"wheel",wheel.__version__)' | tee "$out/build-tools.txt"
mkdir "$tmp/wheels"; chown "$frappe_uid:$frappe_gid" "$tmp/wheels"
as_frappe /usr/bin/python3 -m pip --isolated wheel --no-index --no-deps --no-build-isolation --wheel-dir "$tmp/wheels" apps/lifeline_hospitality
shopt -s nullglob
wheels=("$tmp/wheels"/lifeline_hospitality-0.1.0-*.whl)
[ "${#wheels[@]}" -eq 1 ]
sha256sum "${wheels[0]}" > "$out/application-wheel.sha256"
as_frappe env/bin/python -m pip --isolated install --no-index --no-deps "${wheels[0]}"
else
  as_frappe bench --version | tee "$out/bench-version.txt"
  grep -Fx '5.31.1' "$out/bench-version.txt"
  as_frappe env/bin/python -c 'import importlib.metadata as m; assert m.version("frappe")=="16.65.0+lifeline.pdf2" and m.version("erpnext")=="16.63.0"'
  printf '%s\n' '{"classification":"PREINSTALLED_COMBINED_BROWSER_RUNTIME","packages_reinstalled":false,"release_authorized":false}' > "$out/runtime-admission.json"
fi
as_frappe env/bin/python -m pip check
as_frappe env/bin/python -c 'import lifeline_hospitality; print("Lifeline package import verified")'
cp "$repo/ci/verify_native_imports.py" "$tmp/verify_native_imports.py"; chmod 644 "$tmp/verify_native_imports.py"
as_frappe env/bin/python "$tmp/verify_native_imports.py" "$bench_dir/apps/lifeline_hospitality/lifeline_hospitality" | tee "$out/installed-source-identity.json"
as_frappe python3 -c 'from pathlib import Path; p=Path("sites/apps.txt"); s=p.read_text(); assert "lifeline_hospitality" not in s.splitlines(); p.write_text(s.rstrip()+"\nlifeline_hospitality\n")'
for key in redis_cache redis_queue redis_socketio; do as_frappe bench set-config -g "$key" redis://127.0.0.1:16379; done
as_frappe bench new-site lifeline-v4.test --db-host 127.0.0.1 --db-port 13306 --mariadb-user-host-login-scope=127.0.0.1 --db-root-username lifeline_fixture_admin --db-root-password "$db_admin" --admin-password "$site_admin" --install-app erpnext
unset db_admin site_admin
as_frappe bench --site lifeline-v4.test set-config -p lifeline_synthetic_demo 1
as_frappe env/bin/python "$tmp/native_fixture.py" --sites-path "$bench_dir/sites" --phase roles
as_frappe bench --site lifeline-v4.test install-app lifeline_hospitality
as_frappe bench --site lifeline-v4.test list-apps | tee "$out/installed-apps.txt"
as_frappe env/bin/python "$tmp/native_fixture.py" --sites-path "$bench_dir/sites" --phase fixture --complete-native-setup | tee "$out/fixture.json"
# The digest-pinned production publisher stores built assets outside sites.
# CI overrides the publisher entrypoint, so restore the normal asset link
# before invoking the real native login and Desk templates.
if [ "$runtime_mode" = publisher ]; then
  python3 "$repo/ci/link_publisher_assets.py" --bench "$bench_dir" --work "$tmp" | tee "$out/publisher-assets.json"
else
  # Native Desk page JS/JSON is stored in the application page package,
  # not a public directory. Link actual public assets only when present.
  public_dir="$bench_dir/apps/lifeline_hospitality/lifeline_hospitality/public"
  link="$bench_dir/sites/assets/lifeline_hospitality"
  test ! -L "$public_dir"
  if [ -d "$public_dir" ]; then
    if [ ! -e "$link" ] && [ ! -L "$link" ]; then as_frappe ln -s "$public_dir" "$link"; fi
    test -L "$link" && test "$(readlink -f "$link")" = "$public_dir"
  else
    test ! -e "$public_dir" && test ! -e "$link"
    if [ -L "$link" ]; then test "$(readlink -m "$link")" = "$public_dir"; fi
  fi
fi
as_frappe test -r "$bench_dir/sites/assets/assets.json"
# Banking Vite's direct entry resources are not covered by the 86 Desk bundles.
# Record their actual image bytes as a separate preflight before starting TLS.
as_frappe env/bin/python - "$bench_dir" "$repo/ci" <<'PY' | tee "$out/banking-entry-assets.json"
import json,pathlib,sys
sys.path.insert(0,sys.argv[2])
from banking_asset_preflight import entry_assets
bench=pathlib.Path(sys.argv[1])
root=(bench/'sites/assets/erpnext/banking').resolve()
assert root.is_relative_to(bench.resolve()),'Unexpected banking asset root'
rows=entry_assets(root)
print(json.dumps({'classification':'SCOPED_BANKING_ENTRY_ASSET_BYTES_NOT_RELEASE','assets':rows,'emitted_code_inventory':True,'dynamic_imports':'NOT_VERIFIED','release_authorized':False}))
PY

# Native browser qualification is independent of the financial golden-case job.
if [ "$runtime_mode" = ubuntu-combined ]; then
  test "${LIFELINE_BROWSER_MODE:-container}" = host
  command -v openssl
elif [ "${LIFELINE_BROWSER_MODE:-container}" = host ]; then
  apt-get -y --no-remove --no-install-recommends install openssl
else
  apt-get -y --no-remove --no-install-recommends install chromium chromium-driver python3-selenium libnss3-tools openssl
fi
cp "$repo/ci/native_browser_acceptance.py" "$tmp/native_browser_acceptance.py"
cp "$repo/ci/native_durability.py" "$tmp/native_durability.py"
chmod 644 "$tmp/native_durability.py"
cp "$repo/ci/github_browser_context.py" "$tmp/github_browser_context.py"; chmod 644 "$tmp/github_browser_context.py"
chmod 644 "$tmp/native_browser_acceptance.py"
mkdir "$tmp/browser"; chown "$frappe_uid:$frappe_gid" "$tmp/browser"; chmod 700 "$tmp/browser"
# Ephemeral synthetic CA and exact DNS certificate. Trust only in a dedicated
# browser profile; never disable certificate verification or the sandbox.
mkdir -p "$tmp/browser/home/.pki/nssdb"
chown -R "$frappe_uid:$frappe_gid" "$tmp/browser/home"
printf '%s\n' '127.0.0.1 lifeline-v4.test' >> /etc/hosts
openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 1 -subj '/CN=Lifeline disposable CI test CA' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' -keyout "$tmp/browser/ca.key" -out "$tmp/browser/ca.pem" >/dev/null 2>&1
openssl req -new -newkey rsa:2048 -nodes -sha256 -subj '/CN=lifeline-v4.test' -keyout "$tmp/browser/tls.key" -out "$tmp/browser/tls.csr" >/dev/null 2>&1
printf '%s\n' 'subjectAltName=DNS:lifeline-v4.test' 'basicConstraints=critical,CA:FALSE' 'keyUsage=critical,digitalSignature,keyEncipherment' 'extendedKeyUsage=serverAuth' > "$tmp/browser/tls.ext"
openssl x509 -req -in "$tmp/browser/tls.csr" -CA "$tmp/browser/ca.pem" -CAkey "$tmp/browser/ca.key" -CAcreateserial -days 1 -sha256 -extfile "$tmp/browser/tls.ext" -out "$tmp/browser/tls.pem" >/dev/null 2>&1
rm -f "$tmp/browser/ca.key" "$tmp/browser/tls.csr" "$tmp/browser/tls.ext" "$tmp/browser/ca.srl"
chown "$frappe_uid:$frappe_gid" "$tmp/browser/tls.key" "$tmp/browser/tls.pem" "$tmp/browser/ca.pem"
chmod 600 "$tmp/browser/tls.key"
if [ "${LIFELINE_BROWSER_MODE:-container}" != host ]; then
  as_frappe env HOME="$tmp/browser/home" certutil -N -d "sql:$tmp/browser/home/.pki/nssdb" --empty-password
  as_frappe env HOME="$tmp/browser/home" certutil -A -d "sql:$tmp/browser/home/.pki/nssdb" -n lifeline-disposable-ci-ca -t 'C,,' -i "$tmp/browser/ca.pem"
fi
as_frappe env/bin/python "$tmp/native_browser_acceptance.py" prepare --bench "$bench_dir" --work "$tmp/browser" | tee "$out/native-page-preflight.json"
# No debugger, public bind, privilege expansion or browser sandbox bypass.
serve_phase=serve
if [ "${LIFELINE_BROWSER_MODE:-container}" = host ]; then serve_phase=serve-host; fi
as_frappe env/bin/python "$tmp/native_browser_acceptance.py" "$serve_phase" --bench "$bench_dir" --work "$tmp/browser" > "$tmp/browser/server.log" 2>&1 & web_pid=$!
ready=0
for _ in $(seq 1 30); do
  if ! kill -0 "$web_pid" 2>/dev/null; then echo "Native server exited before TLS readiness"; break; fi
  if as_frappe /usr/bin/python3 -c 'import ssl,sys,urllib.request; op=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=sys.argv[1]))); r=op.open("https://lifeline-v4.test:18080/login",timeout=2); assert r.status==200 and r.geturl().startswith("https://lifeline-v4.test:18080/"); print("Verified HTTPS readiness: HTTP",r.status)' "$tmp/browser/ca.pem" > "$tmp/browser/readiness.log" 2>&1; then ready=1; break; fi
  sleep 1
done
if [ "$ready" != 1 ]; then
  # Only bounded exception classes, file/line references and status diagnostics.
  # Never persist cookies, configuration values, or server request payloads.
  /usr/bin/python3 - "$tmp/browser/readiness.log" "$tmp/browser/server.log" <<'PY'
import pathlib,re,sys
for name in sys.argv[1:]:
    p=pathlib.Path(name)
    if not p.is_file():continue
    for line in p.read_text(errors="replace").splitlines()[-70:]:
        if re.search(r'(?i)(password|secret|token|authorization|cookie|credential|site_config)',line):continue
        if re.search(r'(Error|Exception|Traceback|File ".*", line [0-9]+|Running on|HTTP/[0-9.]+)',line):
            print(p.name+": "+line[:300])
PY
  exit 1
fi
cat "$tmp/browser/readiness.log"
# Native short queue and bounded due trigger; no direct scan or UI-injected alert.
as_frappe bench worker --queue short > "$tmp/rq-worker.log" 2>&1 & rq_worker_pid=$!
sleep 2
kill -0 "$rq_worker_pid"
as_frappe bench --site lifeline-v4.test execute lifeline_hospitality.due_trigger.run --kwargs '{"seconds":600}' > "$tmp/rq-trigger.log" 2>&1 & due_trigger_pid=$!
kill -0 "$due_trigger_pid"
if [ "${LIFELINE_BROWSER_MODE:-container}" = host ]; then
  # Synthetic credential and public CA only; no database config, private key or logs.
  handoff=/tmp/lifeline-browser-handoff
  mkdir -m 700 "$handoff"
  install -m 600 "$tmp/browser/credential.json" "$handoff/credential.json"
  rm -f "$tmp/browser/credential.json"
  install -m 600 "$tmp/browser/ca.pem" "$handoff/ca.pem"
  touch "$handoff/ready"
  for _ in $(seq 1 300); do
    [ -f "$handoff/accepted" ] && break
    kill -0 "$web_pid" || exit 1
    sleep 1
  done
  test -f "$handoff/accepted"
  rm -rf "$handoff"
else
  as_frappe env HOME="$tmp/browser/home" /usr/bin/python3 "$tmp/native_browser_acceptance.py" browser --bench "$bench_dir" --work "$tmp/browser" | tee "$out/browser-result.json"
fi
as_frappe env/bin/python "$tmp/native_browser_acceptance.py" readback --bench "$bench_dir" --work "$tmp/browser" | tee "$out/browser-readback.json"
kill "$web_pid"; wait "$web_pid" || true; web_pid=
printf '%s\n' '{"classification":"SCOPED_NATIVE_BROWSER_SYNTHETIC","release_authorized":false,"physical_hardware":"NOT_RUN","production_acceptance":"NOT_RUN"}' > "$out/scope.json"
