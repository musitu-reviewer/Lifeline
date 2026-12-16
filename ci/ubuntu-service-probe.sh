#!/bin/bash
# Scoped disposable Ubuntu service compatibility. No live data or external listeners.
set -euo pipefail
umask 077
python3.14 ci/github_qualification_context.py ubuntu_p0_dual_scan
test "$(id -u)" = 0
. /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 26.04
out="$PWD/service-evidence"; mkdir -p "$out"
work=$(mktemp -d /tmp/lifeline-ubuntu-services.XXXXXXXX)
db_pid= redis_pid= created_policy=0
cleanup() {
    if [ -n "$redis_pid" ]; then kill "$redis_pid" 2>/dev/null || true; wait "$redis_pid" 2>/dev/null || true; fi
    if [ -n "$db_pid" ]; then kill "$db_pid" 2>/dev/null || true; wait "$db_pid" 2>/dev/null || true; fi
    if [ "$created_policy" = 1 ]; then rm -f /usr/sbin/policy-rc.d; fi
    rm -rf "$work"
}
trap cleanup EXIT
export DEBIAN_FRONTEND=noninteractive
if [ ! -e /usr/sbin/policy-rc.d ]; then
    printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
    chmod 755 /usr/sbin/policy-rc.d
    created_policy=1
fi
apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false update
apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false -y --no-remove --no-install-recommends install mariadb-server redis-server restic poppler-utils
apt-get check
test -z "$(dpkg --audit)"
if pgrep -x mariadbd || pgrep -x redis-server; then echo "Unexpected service already running"; exit 1; fi
chmod 755 "$work"
mkdir "$work/db" "$work/redis" "$work/source"
chown mysql:mysql "$work/db"
chown redis:redis "$work/redis"
mariadb-install-db --no-defaults --user=mysql --datadir="$work/db" --auth-root-authentication-method=socket --skip-test-db > "$work/mariadb-init.log" 2>&1
start_db() {
    mariadbd --no-defaults --user=mysql --datadir="$work/db" --skip-networking --socket="$work/db/mysql.sock" --pid-file="$work/db/mysql.pid" > "$work/mariadb.log" 2>&1 & db_pid=$!
    for _ in $(seq 1 60); do
        if mariadb-admin --no-defaults --socket="$work/db/mysql.sock" -u root ping --silent >/dev/null 2>&1; then return; fi
        kill -0 "$db_pid" || return 1
        sleep 1
    done
    return 1
}
sql() { mariadb --no-defaults --socket="$work/db/mysql.sock" -u root --batch --skip-column-names "$@"; }
start_db
sql <<'SQL'
CREATE DATABASE lifeline_fixture;
USE lifeline_fixture;
CREATE TABLE folio (id INT PRIMARY KEY, debit DECIMAL(12,2), credit DECIMAL(12,2)) ENGINE=InnoDB;
START TRANSACTION;
INSERT INTO folio VALUES(1,15.00,15.00);
COMMIT;
START TRANSACTION;
INSERT INTO folio VALUES(2,20.00,20.00);
ROLLBACK;
SQL
test "$(sql -e 'SELECT CONCAT(COUNT(*),":",SUM(debit),":",SUM(credit)) FROM lifeline_fixture.folio')" = '1:15.00:15.00'
kill -TERM "$db_pid"; wait "$db_pid"; db_pid=
start_db
test "$(sql -e 'SELECT CONCAT(COUNT(*),":",SUM(debit),":",SUM(credit)) FROM lifeline_fixture.folio')" = '1:15.00:15.00'
mariadb-dump --no-defaults --socket="$work/db/mysql.sock" -u root --single-transaction lifeline_fixture > "$work/source/folio.sql"
sql -e 'CREATE DATABASE lifeline_restore'
sql lifeline_restore < "$work/source/folio.sql"
test "$(sql -e 'SELECT CONCAT(COUNT(*),":",SUM(debit),":",SUM(credit)) FROM lifeline_restore.folio')" = '1:15.00:15.00'
mariadb --version > "$out/mariadb-version.txt"
start_redis() {
    runuser -u redis -- redis-server --port 0 --unixsocket "$work/redis/redis.sock" --unixsocketperm 700 --dir "$work/redis" --appendonly yes --appendfsync always --save '' --protected-mode yes > "$work/redis.log" 2>&1 & redis_pid=$!
    for _ in $(seq 1 30); do
        if runuser -u redis -- redis-cli -s "$work/redis/redis.sock" ping 2>/dev/null | grep -qx PONG; then return; fi
        kill -0 "$redis_pid" || return 1
        sleep 1
    done
    return 1
}
start_redis
runuser -u redis -- redis-cli -s "$work/redis/redis.sock" SET lifeline:fixture 1500 | grep -qx OK
runuser -u redis -- redis-cli -s "$work/redis/redis.sock" SHUTDOWN
wait "$redis_pid"; redis_pid=
start_redis
test "$(runuser -u redis -- redis-cli -s "$work/redis/redis.sock" GET lifeline:fixture)" = 1500
runuser -u redis -- redis-cli -s "$work/redis/redis.sock" SHUTDOWN
wait "$redis_pid"; redis_pid=
redis-server --version > "$out/redis-version.txt"
python3.14 -c 'import secrets;print(secrets.token_urlsafe(32))' > "$work/restic-password"
export RESTIC_PASSWORD_FILE="$work/restic-password"
restic -r "$work/repository" init > "$out/restic-init.txt"
restic -r "$work/repository" backup "$work/source" > "$out/restic-backup.txt"
restic -r "$work/repository" check --read-data > "$out/restic-check.txt"
restic -r "$work/repository" restore latest --target "$work/restored" > "$out/restic-restore.txt"
cmp "$work/source/folio.sql" "$work/restored$work/source/folio.sql"
restic version > "$out/restic-version.txt"
pdftotext -v > "$out/poppler-version.txt" 2>&1
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/dpkg-inventory.tsv"
printf '%s\n' '{"classification":"SCOPED_UBUNTU_NATIVE_SERVICE_FUNCTIONS","mariadb_commit_rollback":"PASS","mariadb_restart":"PASS","mariadb_dump_restore":"PASS","redis_aof_restart":"PASS","restic_byte_exact_restore":"PASS","frappe_native_site":"NOT_RUN","full_runtime_scan":"NOT_RUN","release_authorized":false}' | tee "$out/report.json"
