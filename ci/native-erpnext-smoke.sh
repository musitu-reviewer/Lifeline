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
# Some publisher images have a nonroot UID with primary group 0.
# Assign a dedicated unprivileged primary group in this disposable fixture only.
if [ "$frappe_gid" -eq 0 ]; then
  groupadd --system lifeline_fixture_app
  usermod -g lifeline_fixture_app frappe
  frappe_gid=$(id -g frappe)
fi
[ "$frappe_gid" -ne 0 ] || { echo 'Refusing root primary group' >&2; exit 1; }
chown -R "$frappe_uid:$frappe_gid" "$bench_dir/apps/lifeline_hospitality"
runuser -u frappe -- test -r "$bench_dir/apps/lifeline_hospitality/pyproject.toml" || { echo 'Application account cannot read recovered package' >&2; exit 1; }
runuser -u frappe -- id | tee -a "$out/application-identity.txt"
echo 'Application ownership and readability verified'
cp "$repo/ci/native_fixture.py" "$tmp/native_fixture.py"; chmod 644 "$tmp/native_fixture.py"
cd "$bench_dir"
as_frappe() { runuser -u frappe -- env HOME=/home/frappe PATH=/home/frappe/.local/bin:/usr/local/bin:/usr/bin:/bin "$@"; }
as_frappe bench version | tee "$out/bench-version.txt"
grep -E '^erpnext[[:space:]]+16\.63\.0([[:space:]]|$)' "$out/bench-version.txt"
grep -E '^frappe[[:space:]]+16\.65\.0([[:space:]]|$)' "$out/bench-version.txt"
as_frappe env/bin/python -m pip install --no-deps --no-build-isolation -e apps/lifeline_hospitality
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
as_frappe bench --site lifeline-v4.test execute lifeline_hospitality.qualification.smoke_tenders --kwargs '{"room":"TEST-02","manager":"manager@example.test"}' | tee "$out/native-tenders.json"
counts | tee "$out/after-tenders-counts.json"
printf '%s\n' '{"classification":"SCOPED_NATIVE_SYNTHETIC_BASELINE","release_authorized":false,"independent_scanners":"NOT_RUN","full_browser":"NOT_RUN"}' > "$out/scope.json"
