#!/bin/bash
# Run only inside a disposable, digest-locked CI container with no live data.
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
[ "$(id -u)" = 0 ]
[ "${CI_COMMIT_SHA:-}" != "" ]
bench_dir=/home/frappe/frappe-bench
[ -d "$bench_dir/apps/frappe" ] && [ -d "$bench_dir/apps/erpnext" ]
[ -x "$bench_dir/env/bin/python" ]
[ ! -e "$bench_dir/sites/lifeline-v4.test" ]
[ ! -e "$bench_dir/apps/lifeline_hospitality" ]
repo=$(pwd)
out="$repo/native-evidence"; mkdir -p "$out"
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false update
if [ ! -e /usr/sbin/policy-rc.d ]; then printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d; chmod 755 /usr/sbin/policy-rc.d; fi
apt-get -y --no-remove --no-install-recommends install mariadb-server redis-server ca-certificates util-linux procps
if pgrep -x mariadbd || pgrep -x redis-server; then echo "Unexpected pre-existing database/cache service" >&2; exit 1; fi
# This is an isolated historical native baseline, not the Ubuntu security candidate.
# All listeners bind to loopback; no shared database or production credentials.
tmp=$(mktemp -d /tmp/lifeline-native.XXXXXXXX)
cleanup() {
  if [ -n "${redis_pid:-}" ]; then kill "$redis_pid" 2>/dev/null || true; fi
  if [ -n "${db_pid:-}" ]; then kill "$db_pid" 2>/dev/null || true; wait "$db_pid" 2>/dev/null || true; fi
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
frappe_uid=$(id -u frappe)
frappe_gid=$(id -g frappe)
printf 'Publisher application identity: uid=%s gid=%s\n' "$frappe_uid" "$frappe_gid" | tee "$out/application-identity.txt"
[ "$frappe_uid" -ne 0 ] || { echo 'Refusing root application UID' >&2; exit 1; }
# Publisher images may have a nonroot UID with primary group 0.
# Drop privileges explicitly for every app process, without a recursive
# usermod of the large publisher home directory or retaining root groups.
if [ "$frappe_gid" -eq 0 ]; then
  groupadd --system lifeline_fixture_app
  frappe_gid=$(getent group lifeline_fixture_app | cut -d: -f3)
fi
[ "$frappe_gid" -ne 0 ] || { echo 'Refusing root primary group' >&2; exit 1; }
# The pinned publisher may install Node under its NVM tree, outside
# the system PATH. Discover the actual executable rather than downloading
# another runtime or guessing a version. Fail if distinct candidates exist.
publisher_node_dir=""
for candidate in /home/frappe/.nvm/versions/node/*/bin /usr/local/bin /usr/bin; do
  [ -x "$candidate/node" ] || continue
  if [ -n "$publisher_node_dir" ]; then
    [ "$(readlink -f "$publisher_node_dir/node")" = "$(readlink -f "$candidate/node")" ] || { echo 'Ambiguous publisher Node installations' >&2; exit 1; }
  else
    publisher_node_dir="$candidate"
  fi
done
[ -n "$publisher_node_dir" ] || { echo 'Publisher Node executable absent from approved locations' >&2; exit 1; }
as_frappe() {
  setpriv --reuid="$frappe_uid" --regid="$frappe_gid" --clear-groups --no-new-privs env HOME=/home/frappe USER=frappe LOGNAME=frappe PATH="$publisher_node_dir:/home/frappe/.local/bin:/usr/local/bin:/usr/bin:/bin" "$@"
}
[ "$(as_frappe id -u)" = "$frappe_uid" ]
[ "$(as_frappe id -g)" = "$frappe_gid" ]
[ "$(as_frappe id -G)" = "$frappe_gid" ]
# Runtime discovery must succeed as the same restricted account used by Bench.
as_frappe sh -c 'command -v node && command -v yarn' | tee "$out/publisher-runtime-paths.txt"
as_frappe node --version | tee "$out/publisher-node-version.txt"
as_frappe yarn --version | tee "$out/publisher-yarn-version.txt"
chown -R "$frappe_uid:$frappe_gid" "$bench_dir/apps/lifeline_hospitality"
as_frappe test -r "$bench_dir/apps/lifeline_hospitality/pyproject.toml" || { echo 'Application account cannot read recovered package' >&2; exit 1; }
as_frappe id | tee -a "$out/application-identity.txt"
echo 'Application ownership and readability verified'
cp "$repo/ci/native_fixture.py" "$tmp/native_fixture.py"; chmod 644 "$tmp/native_fixture.py"
cd "$bench_dir"
as_frappe bench version | tee "$out/bench-version.txt"
grep -E '^erpnext[[:space:]]+16\.63\.0([[:space:]]|$)' "$out/bench-version.txt"
grep -E '^frappe[[:space:]]+16\.65\.0([[:space:]]|$)' "$out/bench-version.txt"
# Recover exact historical dependency declarations before adding build tools.
mkdir -p "$out/publisher-inventory"
env/bin/python "$repo/ci/native_inventory.py" --bench "$bench_dir" --out "$out/publisher-inventory"
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/publisher-inventory/dpkg.tsv"
as_frappe node --version > "$out/publisher-inventory/node-version.txt"
as_frappe yarn --version > "$out/publisher-inventory/yarn-version.txt"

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
as_frappe env/bin/python -m pip check
as_frappe env/bin/python -c 'import lifeline_hospitality; print("Lifeline package import verified")'
as_frappe python3 -c 'from pathlib import Path; p=Path("sites/apps.txt"); s=p.read_text(); assert "lifeline_hospitality" not in s.splitlines(); p.write_text(s.rstrip()+"\nlifeline_hospitality\n")'
for key in redis_cache redis_queue redis_socketio; do as_frappe bench set-config -g "$key" redis://127.0.0.1:16379; done
as_frappe bench new-site lifeline-v4.test --db-host 127.0.0.1 --db-port 13306 --mariadb-user-host-login-scope=127.0.0.1 --db-root-username lifeline_fixture_admin --db-root-password "$db_admin" --admin-password "$site_admin" --install-app erpnext
unset db_admin site_admin
as_frappe bench --site lifeline-v4.test set-config -p lifeline_synthetic_demo 1
as_frappe env/bin/python "$tmp/native_fixture.py" --sites-path "$bench_dir/sites" --phase roles
as_frappe bench --site lifeline-v4.test install-app lifeline_hospitality
as_frappe bench --site lifeline-v4.test list-apps | tee "$out/installed-apps.txt"
as_frappe env/bin/python "$tmp/native_fixture.py" --sites-path "$bench_dir/sites" --phase fixture | tee "$out/fixture.json"
counts() { as_frappe env/bin/python "$tmp/native_fixture.py" --sites-path "$bench_dir/sites" --phase counts; }
counts | tee "$out/before-counts.json"
as_frappe bench --site lifeline-v4.test execute lifeline_hospitality.qualification.smoke --kwargs '{"room":"TEST-01","receptionist":"reception@example.test","manager":"manager@example.test"}' | tee "$out/native-smoke.json"
counts | tee "$out/after-smoke-counts.json"
# Split tender remains an independent mandatory integration release gate.
# This branch isolates the already qualified cash scenario, then runs its own
# durability and specialized acceptance checks. No full-financial-pass claim.
printf '%s\n' '{"split_tender":"SEPARATE_INTEGRATION_GATE_NOT_RUN","release_authorized":false}' > "$out/independent-scope.json"
# After non-persistent golden cases, exercise a real committed payment on the
# disposable site, then restart the local database and replay from a new process.
cp "$repo/ci/native_durability.py" "$tmp/native_durability.py"; chmod 644 "$tmp/native_durability.py"
mkdir "$tmp/durable"; chown "$frappe_uid:$frappe_gid" "$tmp/durable"; chmod 700 "$tmp/durable"
as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase record | tee "$out/durability-write.json"
old_db_pid="$db_pid"
kill -TERM "$db_pid"
wait "$db_pid"
db_pid=
test ! -e "$tmp/db/mysql.pid"
mariadbd --no-defaults --user=mysql --datadir="$tmp/db" --bind-address=127.0.0.1 --port=13306 --socket="$tmp/db/mysql.sock" --pid-file="$tmp/db/mysql.pid" --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --skip-name-resolve > "$tmp/db-restart.log" 2>&1 & db_pid=$!
[ "$old_db_pid" != "$db_pid" ]
for _ in $(seq 1 60); do mariadb-admin --no-defaults --socket="$tmp/db/mysql.sock" -u root ping --silent >/dev/null 2>&1 && break; sleep 1; done
mariadb-admin --no-defaults --socket="$tmp/db/mysql.sock" -u root ping --silent
printf '{"previous_pid":%s,"restarted_pid":%s,"shutdown":"CLEAN","database_ready":true}\n' "$old_db_pid" "$db_pid" > "$out/database-restart.json"
as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase replay | tee "$out/durability-replay.json"
# Real native print HTML and legacy PDF, then independently installed candidate.
apt-get -y --no-remove --no-install-recommends install weasyprint poppler-utils chromium-headless-shell
# Use signed distribution Chromium rather than a stale implicit download.
chromium_path=/usr/bin/chromium-headless-shell
test -x "$chromium_path"
as_frappe "$chromium_path" --version | tee "$out/chromium-version.txt"
as_frappe bench set-config -g chromium_path "$chromium_path"
# Require actual publisher asset manifest, as in native browser qualification.
python3 "$repo/ci/link_publisher_assets.py" --bench "$bench_dir" --work "$tmp" | tee "$out/publisher-assets.json"
/usr/bin/python3 -c 'import weasyprint; print(weasyprint.__version__)' | tee "$out/weasyprint-version.txt"
cp "$repo/ci/native_pdf_parity.py" "$tmp/native_pdf_parity.py"; chmod 644 "$tmp/native_pdf_parity.py"
cp "$repo/ci/verify_financial_pdf.py" "$tmp/verify_financial_pdf.py"; chmod 644 "$tmp/verify_financial_pdf.py"
mkdir "$tmp/pdf"; chown "$frappe_uid:$frappe_gid" "$tmp/pdf"; chmod 700 "$tmp/pdf"
as_frappe env/bin/python "$tmp/native_pdf_parity.py" extract --bench "$bench_dir" --work "$tmp/pdf" --state "$tmp/durable/durability-state.json"
# No remote asset requests and no network access for the candidate renderer.
unshare --net -- setpriv --reuid="$frappe_uid" --regid="$frappe_gid" --clear-groups --no-new-privs env -i HOME=/home/frappe PATH=/usr/bin:/bin CI="$CI" CI_PROJECT_ID="$CI_PROJECT_ID" /usr/bin/python3 "$tmp/native_pdf_parity.py" render --bench "$bench_dir" --work "$tmp/pdf" --state "$tmp/durable/durability-state.json"
mkdir "$out/native-pdf"
cp "$tmp/pdf/"*.pdf "$tmp/pdf/manifest.json" "$out/native-pdf/"
python3 "$tmp/native_pdf_parity.py" compare --bench "$bench_dir" --work "$tmp/pdf" --state "$tmp/durable/durability-state.json" | tee "$out/native-pdf/comparison.json"
printf '%s\n' '{"classification":"SCOPED_NATIVE_SYNTHETIC_BASELINE","release_authorized":false,"independent_scanners":"NOT_RUN","full_browser":"NOT_RUN"}' > "$out/scope.json"
