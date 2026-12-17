# Sourced only by the guarded disposable native harness after prior-site installation.
test "${LIFELINE_QUALIFICATION_MODE:-}" = installation-rehearsal
test "$runtime_mode" = publisher
test "$GITHUB_WORKFLOW" = 'Hospitality V4 synthetic installation rollback'
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$(git -c safe.directory="$repo" -C "$repo" rev-parse HEAD)" = "$GITHUB_SHA"
scenario=${LIFELINE_UPGRADE_SCENARIO:-success}
case "$scenario" in success|failed-post-migration|interrupted-post-migration) ;; *) exit 1;; esac
prior='65fd292ccdc65ee38372ca635b325f2942d756f46da51582adcdcd9a6dcd51d0'
prior_wheel="${wheels[0]}"
test -f "$prior_wheel"
mkdir "$tmp/target-source" "$tmp/target-wheels" "$tmp/durable"
cp -a "$repo/lifeline_hospitality/." "$tmp/target-source/"
chown -R "$frappe_uid:$frappe_gid" "$tmp/target-source" "$tmp/target-wheels" "$tmp/durable"
chmod 700 "$tmp/durable"
as_frappe env SOURCE_DATE_EPOCH=1704067200 PYTHONHASHSEED=0 /usr/bin/python3 -m pip --isolated wheel --no-index --no-deps --no-build-isolation --wheel-dir "$tmp/target-wheels" "$tmp/target-source"
target_wheels=("$tmp/target-wheels"/lifeline_hospitality-0.1.0-*.whl)
test "${#target_wheels[@]}" = 1
target_wheel="${target_wheels[0]}"
test -f "$target_wheel"
prior_hash=$(sha256sum "$prior_wheel" | cut -d ' ' -f 1)
target_hash=$(sha256sum "$target_wheel" | cut -d ' ' -f 1)
test "$prior_hash" != "$target_hash"
cp "$repo/ci/native_durability.py" "$repo/ci/github_qualification_context.py" "$tmp/"
chmod 644 "$tmp/native_durability.py" "$tmp/github_qualification_context.py"
state="$tmp/durable/durability-state.json"
as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$state" --phase record | tee "$out/install-prior-record.json"
as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$state" --phase replay | tee "$out/install-prior-readback.json"
site_config="$bench_dir/sites/lifeline-v4.test/site_config.json"
cp -p "$site_config" "$tmp/prior-site-config.json"
chmod 600 "$tmp/prior-site-config.json"
env/bin/python "$repo/ci/native_backup_restore.py" backup --work "$tmp" --config "$site_config" | tee "$out/install-prior-backup.json"
# The prior and new wheel have the same package version: verify exact imported bytes.
verify_version() {
  as_frappe env/bin/python "$tmp/verify_native_imports.py" "$bench_dir/apps/lifeline_hospitality/lifeline_hospitality" || return
  as_frappe env/bin/python -c 'import hashlib,pathlib,lifeline_hospitality.local_model as m; p=pathlib.Path(m.__file__); q=pathlib.Path("apps/lifeline_hospitality/lifeline_hospitality/local_model.py"); assert p.read_bytes()==q.read_bytes(); print("Local selector source SHA256",hashlib.sha256(p.read_bytes()).hexdigest())'
}
app_dir="$bench_dir/apps/lifeline_hospitality"
mv "$app_dir" "$tmp/prior-app"
cp -a "$tmp/target-source" "$app_dir"
chown -R "$frappe_uid:$frappe_gid" "$app_dir"
upgrade_rc=0
as_frappe env/bin/python -m pip --isolated install --no-index --no-deps --force-reinstall "$target_wheel" > "$tmp/upgrade-install.log" 2>&1 || upgrade_rc=$?
if [ "$upgrade_rc" = 0 ]; then
  verify_version > "$out/install-upgraded-source.txt" || upgrade_rc=$?
fi
interrupted=false
if [ "$upgrade_rc" = 0 ]; then
  if [ "$scenario" = interrupted-post-migration ]; then
    # Interrupt a real upgrade worker only after its actual migration returns
    # successfully, before the acceptance readback. No production services.
    mkfifo -m 600 "$tmp/upgrade-continue"
    (
      trap - EXIT
      as_frappe bench --site lifeline-v4.test migrate > "$tmp/upgrade-migrate.log" 2>&1 || exit 1
      printf '%s\n' 'MIGRATION_SUCCEEDED_AWAITING_ACCEPTANCE' > "$tmp/upgrade-checkpoint"
      read -r _ < "$tmp/upgrade-continue"
    ) & upgrade_worker=$!
    for ((i=0;i<900;i++)); do
      [ -f "$tmp/upgrade-checkpoint" ] && break
      kill -0 "$upgrade_worker" 2>/dev/null || break
      sleep 1
    done
    if [ -f "$tmp/upgrade-checkpoint" ] && grep -qx MIGRATION_SUCCEEDED_AWAITING_ACCEPTANCE "$tmp/upgrade-checkpoint" && kill -TERM "$upgrade_worker"; then
      wait "$upgrade_worker" || upgrade_rc=$?
      if [ "$upgrade_rc" = 143 ]; then
        interrupted=true
        cp "$tmp/upgrade-checkpoint" "$out/install-interrupted-checkpoint.txt"
      fi
    else
      kill -TERM "$upgrade_worker" 2>/dev/null || true
      wait "$upgrade_worker" || true
      upgrade_rc=1
    fi
  else
    as_frappe bench --site lifeline-v4.test migrate > "$tmp/upgrade-migrate.log" 2>&1 || upgrade_rc=$?
  fi
fi
if [ "$upgrade_rc" = 0 ] || [ "$interrupted" = true ]; then
  as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$state" --phase replay | tee "$out/install-upgraded-readback.json" || upgrade_rc=1
fi
# Inject a deterministic acceptance failure only after a real successful
# target install, migration and ledger replay on this disposable site.
# Natural failures are not treated as the controlled scenario.
controlled_failure=false
if [ "$scenario" = failed-post-migration ] && [ "$upgrade_rc" = 0 ]; then
  controlled_failure=true
  upgrade_rc=86
  printf '%s\n' 'SYNTHETIC_POST_MIGRATION_ACCEPTANCE_REJECTED' > "$out/install-controlled-failure.txt"
fi
# Always restore the prior version and encrypted pre-upgrade database.
kill -TERM "$db_pid"; wait "$db_pid"; db_pid=
test ! -e "$tmp/db/mysql.sock"
kill -TERM "$redis_pid"; wait "$redis_pid"; redis_pid=
mv "$app_dir" "$tmp/upgraded-app"
mv "$tmp/prior-app" "$app_dir"
as_frappe env/bin/python -m pip --isolated install --no-index --no-deps --force-reinstall "$prior_wheel" > "$tmp/rollback-install.log" 2>&1
verify_version | tee "$out/install-rollback-source.txt"
cp "$tmp/prior-site-config.json" "$site_config"
chown "$frappe_uid:$frappe_gid" "$site_config"
chmod 600 "$site_config"
mkdir "$tmp/restored-db"; chown mysql:mysql "$tmp/restored-db"
mariadb-install-db --no-defaults --user=mysql --datadir="$tmp/restored-db" --auth-root-authentication-method=socket --skip-test-db > "$tmp/rollback-db-init.log" 2>&1
mariadbd --no-defaults --user=mysql --datadir="$tmp/restored-db" --bind-address=127.0.0.1 --port=13306 --socket="$tmp/restored-db/mysql.sock" --pid-file="$tmp/restored-db/mysql.pid" --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --skip-name-resolve > "$tmp/rollback-db.log" 2>&1 & db_pid=$!
for _ in $(seq 1 60); do mariadb-admin --no-defaults --socket="$tmp/restored-db/mysql.sock" -u root ping --silent >/dev/null 2>&1 && break; sleep 1; done
mariadb-admin --no-defaults --socket="$tmp/restored-db/mysql.sock" -u root ping --silent
env/bin/python "$repo/ci/native_backup_restore.py" restore --work "$tmp" --config "$site_config" | tee "$out/install-rollback-restore.json"
redis-server --bind 127.0.0.1 --port 16379 --save '' --appendonly no --protected-mode yes > "$tmp/rollback-redis.log" 2>&1 & redis_pid=$!
for _ in $(seq 1 30); do redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG && break; sleep 1; done
redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG
as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$state" --phase replay | tee "$out/install-rollback-readback.json"
rm -f "$tmp/recovery-private/backup.aesgcm" "$tmp/recovery-key-private/key" "$tmp/prior-site-config.json"
python3 - "$out" "$prior" "$GITHUB_SHA" "$prior_hash" "$target_hash" "$upgrade_rc" "$scenario" "$controlled_failure" "$interrupted" <<'PY'
import json,sys
from pathlib import Path
out,prior,target,ph,th,rc,scenario,controlled,interrupted=sys.argv[1:]
root=Path(out)
before=json.loads((root/"install-prior-backup.json").read_text())
after=json.loads((root/"install-rollback-restore.json").read_text())
assert before["ciphertext_sha256"]==after["ciphertext_sha256"] and after["fresh_schema"] is True
for name in ("install-prior-readback.json","install-rollback-readback.json")+(("install-upgraded-readback.json",) if rc=="0" or controlled=="true" or interrupted=="true" else ()):
    r=json.loads((root/name).read_text())
    assert r["identical_replays"]==100 and r["duplicate_records"]==0
report={"classification":"SCOPED_NATIVE_APPLICATION_UPGRADE_ROLLBACK","prior_commit":prior,"target_commit":target,"prior_wheel_sha256":ph,"target_wheel_sha256":th,"upgrade_exit":int(rc),"scenario":scenario,"controlled_failure":controlled=="true","rollback":"PASS","restored_database":"PASS","replays_each_stage":100,"duplicates":0,"runtime":"PUBLISHER_BASELINE_ONLY","physical_host":"NOT_RUN","production_key_custody":"NOT_RUN","release_authorized":False}
if scenario=="interrupted-post-migration":
    assert interrupted=="true" and rc=="143" and controlled=="false"
    assert (root/"install-interrupted-checkpoint.txt").read_text().strip()=="MIGRATION_SUCCEEDED_AWAITING_ACCEPTANCE"
    report.update(interrupted=True,migration_checkpoint="PASS",interrupted_worker_exit=int(rc))
(root/"installation-rehearsal.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
PY
if [ "$scenario" = failed-post-migration ]; then
  test "$controlled_failure" = true && test "$upgrade_rc" = 86
elif [ "$scenario" = interrupted-post-migration ]; then
  test "$interrupted" = true && test "$controlled_failure" = false && test "$upgrade_rc" = 143
else
  test "$controlled_failure" = false && test "$upgrade_rc" = 0
fi
mkdir "$out/application-package-NOT-RELEASE"
cp "$prior_wheel" "$out/application-package-NOT-RELEASE/prior-lifeline_hospitality-0.1.0-py3-none-any.whl"
cp "$target_wheel" "$out/application-package-NOT-RELEASE/target-lifeline_hospitality-0.1.0-py3-none-any.whl"
cp "$out/installation-rehearsal.json" "$out/application-package-NOT-RELEASE/"
