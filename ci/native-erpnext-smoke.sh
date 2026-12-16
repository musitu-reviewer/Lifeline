#!/bin/bash
# Run only inside a disposable, digest-locked CI container with no live data.
set -euo pipefail
umask 077
if [ "${GITHUB_ACTIONS:-}" = true ]; then
  python3 ci/github_qualification_context.py native_erpnext_baseline
else
  [ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
  [ "${CI_COMMIT_SHA:-}" != "" ]
fi
[ "$(id -u)" = 0 ]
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
  if [ -n "${due_trigger_pid:-}" ]; then kill "$due_trigger_pid" 2>/dev/null || true; wait "$due_trigger_pid" 2>/dev/null || true; fi
  if [ -n "${rq_worker_pid:-}" ]; then kill "$rq_worker_pid" 2>/dev/null || true; wait "$rq_worker_pid" 2>/dev/null || true; fi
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
as_frappe env/bin/python "$tmp/native_fixture.py" --sites-path "$bench_dir/sites" --phase fixture | tee "$out/fixture.json"
if [ "${LIFELINE_QUALIFICATION_MODE:-financial}" = rq-catchup ]; then
  test "${GITHUB_WORKFLOW:-}" = 'Hospitality V4 native RQ alert qualification'
  test "${GITHUB_ACTIONS:-}" = true
  cp "$repo/ci/native_rq_catchup.py" "$tmp/native_rq_catchup.py"
  cp "$repo/ci/github_qualification_context.py" "$tmp/github_qualification_context.py"
  chmod 644 "$tmp/native_rq_catchup.py" "$tmp/github_qualification_context.py"
  as_frappe env/bin/python "$tmp/native_rq_catchup.py" --sites-path "$bench_dir/sites" --phase prepare | tee "$out/rq-catchup-prepare.json"
  as_frappe bench worker --queue short > "$tmp/rq-worker.log" 2>&1 & rq_worker_pid=$!
  sleep 2
  kill -0 "$rq_worker_pid"
  trigger_start_ns=$(date +%s%N)
  as_frappe bench --site lifeline-v4.test execute lifeline_hospitality.due_trigger.run --kwargs '{"seconds":20}' > "$tmp/rq-trigger.log" 2>&1 & due_trigger_pid=$!
  as_frappe env/bin/python "$tmp/native_rq_catchup.py" --sites-path "$bench_dir/sites" --phase observe --trigger-start-ns "$trigger_start_ns" | tee "$out/rq-catchup-result.json"
  wait "$due_trigger_pid"; due_trigger_pid=
  kill -0 "$rq_worker_pid"
  exit 0
fi
if [ "${LIFELINE_QUALIFICATION_MODE:-financial}" = rq-alert ]; then
  test "${GITHUB_WORKFLOW:-}" = 'Hospitality V4 native RQ alert qualification'
  test "${GITHUB_ACTIONS:-}" = true
  cp "$repo/ci/native_rq_alert.py" "$tmp/native_rq_alert.py"
  cp "$repo/ci/github_qualification_context.py" "$tmp/github_qualification_context.py"
  chmod 644 "$tmp/native_rq_alert.py" "$tmp/github_qualification_context.py"
  as_frappe bench worker --queue short > "$tmp/rq-worker.log" 2>&1 & rq_worker_pid=$!
  sleep 2
  kill -0 "$rq_worker_pid"
  as_frappe bench --site lifeline-v4.test execute lifeline_hospitality.due_trigger.run --kwargs '{"seconds":150}' > "$tmp/rq-trigger.log" 2>&1 & due_trigger_pid=$!
  as_frappe env/bin/python "$tmp/native_rq_alert.py" --sites-path "$bench_dir/sites" | tee "$out/rq-alert-delivery.json"
  wait "$due_trigger_pid"; due_trigger_pid=
  kill -0 "$rq_worker_pid"
  printf '%s\n' '{"classification":"NATIVE_RQ_ALERT_FIXTURE_ONLY","ui_delivery":"NOT_RUN","audio":"NOT_RUN","release_authorized":false}' > "$out/scope.json"
  exit 0
fi
case "${LIFELINE_QUALIFICATION_MODE:-financial}" in
  financial) ;;
  pdf-reference)
    test "${GITHUB_ACTIONS:-}" = true
    test "${GITHUB_REPOSITORY_ID:-}" = 1498891738
    test "${GITHUB_WORKFLOW:-}" = 'Hospitality V4 native financial PDF reference'
    ;;
  *) exit 1 ;;
esac
counts() { as_frappe env/bin/python "$tmp/native_fixture.py" --sites-path "$bench_dir/sites" --phase counts; }
counts | tee "$out/before-counts.json"
run_rollback_case() {
  local name="$1" method="$2" args="$3" rc=0
  as_frappe bench --site lifeline-v4.test execute "$method" --kwargs "$args" | tee "$out/$name.json" || rc=$?
  # Independent connection readback must run even after a failed golden case.
  counts | tee "$out/after-$name-counts.json"
  [ "$rc" -eq 0 ] || return "$rc"
}
run_rollback_case native-smoke lifeline_hospitality.qualification.smoke '{"room":"TEST-01","receptionist":"reception@example.test","manager":"manager@example.test"}'
run_rollback_case native-tenders lifeline_hospitality.qualification.smoke_tenders '{"room":"TEST-02","manager":"manager@example.test"}'
run_rollback_case native-duration-tariffs lifeline_hospitality.qualification.smoke_duration_tariffs '{"room":"TEST-02","manager":"manager@example.test"}'
run_rollback_case native-alert-offline-text lifeline_hospitality.qualification.smoke_alert_lifecycle '{"room":"TEST-02","receptionist":"reception@example.test"}'
# Every rollback golden case must leave the exact independently read baseline.
for path in "$out"/after-native-*-counts.json; do
  cmp "$out/before-counts.json" "$path"
done
# After non-persistent golden cases, exercise a real committed payment on the
# disposable site, then restart the local database and replay from a new process.
cp "$repo/ci/native_durability.py" "$tmp/native_durability.py"; chmod 644 "$tmp/native_durability.py"
cp "$repo/ci/github_qualification_context.py" "$tmp/github_qualification_context.py"; chmod 644 "$tmp/github_qualification_context.py"
mkdir "$tmp/durable"; chown "$frappe_uid:$frappe_gid" "$tmp/durable"; chmod 700 "$tmp/durable"
if [ "${GITHUB_ACTIONS:-}" = true ]; then
  # Exercise actual transaction interruption before commitment. No durable
  # fixture records may survive; the following lost-ack case must still work.
  precommit_rc=0
  as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase abort-before-commit || precommit_rc=$?
  [ "$precommit_rc" -eq 74 ]
  as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase verify-precommit-abort | tee "$out/precommit-exit-rollback.json"
  lost_ack_rc=0
  as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase record-unacknowledged || lost_ack_rc=$?
  [ "$lost_ack_rc" -eq 75 ]
  as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase reconcile-unacknowledged | tee "$out/lost-ack-reconciliation.json"
  # Preserve the prior durability artifact contract using the independently
  # verified reconciliation result, never the precommit oracle alone.
  python3 - "$out/lost-ack-reconciliation.json" "$out/durability-write.json" <<'PY'
import json,sys
from pathlib import Path
r=json.loads(Path(sys.argv[1]).read_text())
assert r["classification"]=="SYNTHETIC_NATIVE_LOST_ACK_RECONCILIATION"
assert r["commit_independently_observed"] is True and r["exact_key_replay"] is True and r["duplicate_records"]==0
Path(sys.argv[2]).write_text(json.dumps({"classification":"SYNTHETIC_NATIVE_DURABILITY_WRITE","counts":r["counts"],"independent_reconciliation":True,"release_authorized":False})+"\n")
PY
else
  as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase record | tee "$out/durability-write.json"
fi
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
# Dedicated native reference generation. Preserve the exact synthetic ledger
# oracle and explicitly distinguish this stage from replacement-renderer parity.
if [ "${LIFELINE_QUALIFICATION_MODE:-financial}" = pdf-reference ]; then
  apt-get -y --no-remove --no-install-recommends install poppler-utils chromium-headless-shell
  chromium_path=/usr/bin/chromium-headless-shell
  test -x "$chromium_path"
  as_frappe "$chromium_path" --version | tee "$out/chromium-version.txt"
  as_frappe bench set-config -g chromium_path "$chromium_path"
  python3 "$repo/ci/link_publisher_assets.py" --bench "$bench_dir" --work "$tmp" --financial-pdf-reference | tee "$out/publisher-assets.json"
  cp "$repo/ci/native_pdf_parity.py" "$repo/ci/verify_financial_pdf.py" "$tmp/"
  chmod 644 "$tmp/native_pdf_parity.py" "$tmp/verify_financial_pdf.py"
  mkdir "$tmp/pdf"; chown "$frappe_uid:$frappe_gid" "$tmp/pdf"; chmod 700 "$tmp/pdf"
  # The financial fixture contains no live records. Never export HTML, site
  # configuration, private fixture state, database files or credentials.
  as_frappe env/bin/python "$tmp/native_pdf_parity.py" extract --bench "$bench_dir" --work "$tmp/pdf" --state "$tmp/durable/durability-state.json"
  mkdir "$out/native-pdf"
  for label in invoice payment receipt; do
    install -m 600 "$tmp/pdf/$label-reference.pdf" "$out/native-pdf/$label-reference.pdf"
  done
  install -m 600 "$tmp/pdf/manifest.json" "$out/native-pdf/manifest.json"
  as_frappe env/bin/python "$tmp/native_pdf_parity.py" verify_reference --bench "$bench_dir" --work "$tmp/pdf" --state "$tmp/durable/durability-state.json" | tee "$out/native-pdf/reference-oracle.json"
  printf '%s\n' '{"classification":"NATIVE_PDF_REFERENCE_ONLY","candidate_renderer":"NOT_RUN","visual_inspection":"NOT_RUN","release_authorized":false}' > "$out/scope.json"
  exit 0
fi
# Independently restore the encrypted synthetic logical backup into a fresh
# data directory and a newly started cache. Keep the original DB offline.
if [ "${GITHUB_ACTIONS:-}" = true ]; then
  cp "$repo/ci/native_backup_restore.py" "$tmp/native_backup_restore.py"; chmod 600 "$tmp/native_backup_restore.py"
  site_config="$bench_dir/sites/lifeline-v4.test/site_config.json"
  env/bin/python "$tmp/native_backup_restore.py" backup --work "$tmp" --config "$site_config" | tee "$out/encrypted-backup.json"
  kill -TERM "$db_pid"; wait "$db_pid"; db_pid=
  test ! -e "$tmp/db/mysql.sock"
  kill -TERM "$redis_pid"; wait "$redis_pid"; redis_pid=
  mkdir "$tmp/restored-db"; chown mysql:mysql "$tmp/restored-db"
  mariadb-install-db --no-defaults --user=mysql --datadir="$tmp/restored-db" --auth-root-authentication-method=socket --skip-test-db > "$tmp/restore-db-init.log" 2>&1
  mariadbd --no-defaults --user=mysql --datadir="$tmp/restored-db" --bind-address=127.0.0.1 --port=13306 --socket="$tmp/restored-db/mysql.sock" --pid-file="$tmp/restored-db/mysql.pid" --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --skip-name-resolve > "$tmp/restore-db.log" 2>&1 & db_pid=$!
  for _ in $(seq 1 60); do mariadb-admin --no-defaults --socket="$tmp/restored-db/mysql.sock" -u root ping --silent >/dev/null 2>&1 && break; sleep 1; done
  mariadb-admin --no-defaults --socket="$tmp/restored-db/mysql.sock" -u root ping --silent
  env/bin/python "$tmp/native_backup_restore.py" restore --work "$tmp" --config "$site_config" | tee "$out/encrypted-restore.json"
  redis-server --bind 127.0.0.1 --port 16379 --save '' --appendonly no --protected-mode yes > "$tmp/restore-redis.log" 2>&1 & redis_pid=$!
  for _ in $(seq 1 30); do redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG && break; sleep 1; done
  redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG
  as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase replay | tee "$out/encrypted-restore-readback.json"
  rm -f "$tmp/recovery-private/backup.aesgcm" "$tmp/recovery-key-private/key"
fi
# Only after verified committed restart/replay, race the same native payment key.
cp "$repo/ci/native_concurrency.py" "$tmp/native_concurrency.py"; chmod 644 "$tmp/native_concurrency.py"
native_concurrency_rc=0
as_frappe env/bin/python "$tmp/native_concurrency.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" | tee "$out/native-concurrency.json" || native_concurrency_rc=$?
if [ "$native_concurrency_rc" -ne 0 ]; then
  # Capture only allowlisted classifications from the disposable server.
  # Raw InnoDB status stays in the private process pipe; no SQL, row values,
  # session IDs, or unredacted server status are saved to evidence.
  socket="$tmp/db/mysql.sock"
  if [ "${GITHUB_ACTIONS:-}" = true ]; then socket="$tmp/restored-db/mysql.sock"; fi
  if [ -S "$socket" ]; then
    mariadb --no-defaults --socket="$socket" -u root --batch --raw --skip-column-names -e 'SHOW ENGINE INNODB STATUS' |
      python3 "$repo/ci/innodb_deadlock_summary.py" | tee "$out/native-deadlock-summary.json" || true
  fi
  exit "$native_concurrency_rc"
fi
printf '%s\n' '{"classification":"SCOPED_NATIVE_SYNTHETIC_BASELINE","release_authorized":false,"independent_scanners":"NOT_RUN","full_browser":"NOT_RUN"}' > "$out/scope.json"
