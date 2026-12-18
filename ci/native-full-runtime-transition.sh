# Sourced only from the exact combined disposable native harness.
test "$runtime_mode" = ubuntu-combined
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$GITHUB_REPOSITORY_ID" = 1498891738
role="$LIFELINE_TRANSITION_ROLE"
scenario="$LIFELINE_UPGRADE_SCENARIO"
case "$role" in prior|target|rollback) ;; *) exit 1;; esac
case "$scenario" in success|failed-post-migration|interrupted-post-migration) ;; *) exit 1;; esac
test "${LIFELINE_QUALIFICATION_MODE}" = "full-transition-$role"
mkdir "$tmp/durable"; chown "$frappe_uid:$frappe_gid" "$tmp/durable"; chmod 700 "$tmp/durable"
for file in native_durability.py native_recovery_attachments.py github_qualification_context.py cross_runner_site_files.py native_runtime_transition_readback.py; do
  cp "$repo/ci/$file" "$tmp/$file"; chmod 644 "$tmp/$file"
done
state="$tmp/durable/durability-state.json"
config="$bench_dir/sites/lifeline-v4.test/site_config.json"
args=(--sites-path "$bench_dir/sites" --state "$state")
transfer=(--work "$tmp" --config "$config" --state "$state")
if [ "$role" = prior ]; then
  as_frappe env/bin/python "$tmp/native_durability.py" "${args[@]}" --phase record | tee "$out/record.json"
  as_frappe env/bin/python "$tmp/native_recovery_attachments.py" seed "${args[@]}" | tee "$out/attachments.json"
  env/bin/python "$repo/ci/native_runtime_handoff.py" export "${transfer[@]}" | tee "$out/transfer.json"
else
  kill -TERM "$db_pid"; wait "$db_pid"; db_pid=
  test ! -e "$tmp/db/mysql.sock"
  kill -TERM "$redis_pid"; wait "$redis_pid"; redis_pid=
  mkdir "$tmp/restored-db"; chown mysql:mysql "$tmp/restored-db"
  mariadb-install-db --no-defaults --user=mysql --datadir="$tmp/restored-db" --auth-root-authentication-method=socket --skip-test-db > "$tmp/restore-db-init.log" 2>&1
  mariadbd --no-defaults --user=mysql --datadir="$tmp/restored-db" --bind-address=127.0.0.1 --port=13306 --socket="$tmp/restored-db/mysql.sock" --pid-file="$tmp/restored-db/mysql.pid" --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --skip-name-resolve > "$tmp/restore-db.log" 2>&1 & db_pid=$!
  for _ in $(seq 1 60); do mariadb-admin --no-defaults --socket="$tmp/restored-db/mysql.sock" -u root ping --silent >/dev/null 2>&1 && break; sleep 1; done
  mariadb-admin --no-defaults --socket="$tmp/restored-db/mysql.sock" -u root ping --silent
  env/bin/python "$repo/ci/native_runtime_handoff.py" restore "${transfer[@]}" | tee "$out/transfer.json"
  redis-server --bind 127.0.0.1 --port 16379 --save '' --appendonly no --protected-mode yes > "$tmp/restore-redis.log" 2>&1 & redis_pid=$!
  for _ in $(seq 1 30); do redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG && break; sleep 1; done
  redis-cli -h 127.0.0.1 -p 16379 ping | grep -qx PONG
fi
upgrade_rc=0
if [ "$role" = target ]; then
  if [ "$scenario" = interrupted-post-migration ]; then
    mkfifo -m 600 "$tmp/upgrade-continue"
    (
      trap - EXIT
      as_frappe bench --site lifeline-v4.test migrate > "$tmp/upgrade-migrate.log" 2>&1 || exit 1
      printf '%s\n' MIGRATION_SUCCEEDED_AWAITING_ACCEPTANCE > "$tmp/upgrade-checkpoint"
      read -r _ < "$tmp/upgrade-continue"
    ) & worker=$!
    for ((i=0;i<900;i++)); do
      [ -f "$tmp/upgrade-checkpoint" ] && break
      kill -0 "$worker" 2>/dev/null || break
      sleep 1
    done
    if [ ! -f "$tmp/upgrade-checkpoint" ]; then
      kill -TERM "$worker" 2>/dev/null || true
      wait "$worker" || true
      exit 1
    fi
    grep -qx MIGRATION_SUCCEEDED_AWAITING_ACCEPTANCE "$tmp/upgrade-checkpoint"
    kill -TERM "$worker"
    wait "$worker" || upgrade_rc=$?
    test "$upgrade_rc" = 143
    cp "$tmp/upgrade-checkpoint" "$out/interrupted-checkpoint.txt"
  else
    as_frappe bench --site lifeline-v4.test migrate > "$tmp/upgrade-migrate.log" 2>&1
  fi
fi
as_frappe env/bin/python "$tmp/native_durability.py" "${args[@]}" --phase replay | tee "$out/replay.json"
as_frappe env/bin/python "$tmp/native_recovery_attachments.py" verify "${args[@]}" | tee "$out/attachment-readback.json"
as_frappe env/bin/python "$tmp/native_runtime_transition_readback.py" "${args[@]}" | tee "$out/financial-readback.json"
if [ "$role" = target ] && [ "$scenario" = failed-post-migration ]; then
  test "$upgrade_rc" = 0
  upgrade_rc=86
  printf '%s\n' SYNTHETIC_POST_MIGRATION_ACCEPTANCE_REJECTED > "$out/controlled-failure.txt"
fi
python3 - "$out" "$role" "$scenario" "$upgrade_rc" <<'PY'
import json,sys,pathlib
out,role,scenario,rc=sys.argv[1:]
root=pathlib.Path(out)
t=json.loads((root/"transfer.json").read_text());r=json.loads((root/"replay.json").read_text());f=json.loads((root/"financial-readback.json").read_text())
assert r["identical_replays"]==100 and r["duplicate_records"]==0
assert t["native_ledger_sha256"]==f["native_ledger_sha256"] and t["attachment_manifest_sha256"]==f["attachment_manifest_sha256"] and f["shift_difference_minor"]=="0"
expected={"success":0,"failed-post-migration":86,"interrupted-post-migration":143}[scenario] if role=="target" else 0
assert int(rc)==expected
result={"classification":"SCOPED_NATIVE_TRANSITION_CONTAINER_PHASE_NOT_RELEASE","role":role,"scenario":scenario,"upgrade_exit":int(rc),"migration":"PASS" if role=="target" else "NOT_RUN","fresh_schema":t.get("fresh_schema",False),"ciphertext_sha256":t["ciphertext_sha256"],"native_ledger_sha256":f["native_ledger_sha256"],"attachment_manifest_sha256":f["attachment_manifest_sha256"],"identical_replays":100,"duplicate_records":0,"shift_difference_minor":"0","release_authorized":False}
(root/"transition-phase.json").write_text(json.dumps(result,sort_keys=True)+"\n")
print(json.dumps(result))
PY
# The host orchestrator observes these real exit statuses before restoring prior.
exit "$upgrade_rc"
