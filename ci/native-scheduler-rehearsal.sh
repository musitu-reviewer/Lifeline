# Sourced only inside the exact synthetic native qualification context.
test "${GITHUB_ACTIONS:-}" = true
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "${LIFELINE_QUALIFICATION_MODE:-}" = scheduler-lifecycle
case "$runtime_mode" in
  publisher) test "$GITHUB_WORKFLOW" = 'Hospitality V4 isolated native scheduler lifecycle';;
  ubuntu-combined) test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration';;
  *) exit 1;;
esac
cp "$repo/ci/native_durability.py" "$repo/ci/github_qualification_context.py" "$repo/ci/native_scheduler_lifecycle.py" "$tmp/"
chmod 644 "$tmp/native_durability.py" "$tmp/github_qualification_context.py" "$tmp/native_scheduler_lifecycle.py"
as_frappe bench set-config -g -p scheduler_tick_interval 2
as_frappe bench --site lifeline-v4.test set-config -p pause_scheduler 0
as_frappe bench --site lifeline-v4.test set-config -p disable_scheduler 0
as_frappe env/bin/python "$tmp/native_scheduler_lifecycle.py" --sites-path "$bench_dir/sites" --phase prepare | tee "$out/scheduler-prepare.json"
# Own the real restricted Python process, not an asynchronous
# shell/Bench wrapper whose exit can leave its child holding FLOCK.
exec_frappe_cli() {
  cd "$bench_dir/sites"
  exec setpriv --reuid="$frappe_uid" --regid="$frappe_gid" --clear-groups --no-new-privs env HOME="$app_home" USER="$app_user" LOGNAME="$app_user" PATH="$app_path" "$bench_dir/env/bin/python" -m frappe.utils.bench_helper frappe "$@"
}
stop_scheduler() {
  local pid="$due_trigger_pid" rc=0
  test -n "$pid"
  kill -TERM "$pid"
  wait "$pid" || rc=$?
  test "$rc" = 0 || test "$rc" = 143
  test ! -e "/proc/$pid"
  due_trigger_pid=
}
exec_frappe_cli worker --queue default > "$tmp/rq-worker.log" 2>&1 & rq_worker_pid=$!
exec_frappe_cli schedule > "$tmp/scheduler.log" 2>&1 & due_trigger_pid=$!
as_frappe env/bin/python "$tmp/native_scheduler_lifecycle.py" --sites-path "$bench_dir/sites" --phase observe | tee "$out/scheduler-observe.json"
stop_scheduler
as_frappe env/bin/python "$tmp/native_scheduler_lifecycle.py" --sites-path "$bench_dir/sites" --phase stopped | tee "$out/scheduler-stopped.json"
exec_frappe_cli schedule > "$tmp/scheduler-restart.log" 2>&1 & due_trigger_pid=$!
for i in $(seq 1 20); do
  if as_frappe env/bin/python -c 'from frappe.utils.scheduler import is_schduler_process_running; assert is_schduler_process_running()'; then break; fi
  sleep 1
done
as_frappe env/bin/python "$tmp/native_scheduler_lifecycle.py" --sites-path "$bench_dir/sites" --phase restart | tee "$out/scheduler-restart.json"
stop_scheduler
as_frappe env/bin/python "$tmp/native_scheduler_lifecycle.py" --sites-path "$bench_dir/sites" --phase stopped | tee "$out/scheduler-final-stop.json"
kill -TERM "$rq_worker_pid"; worker_rc=0; wait "$rq_worker_pid" || worker_rc=$?
test "$worker_rc" = 0 || test "$worker_rc" = 143
test ! -e "/proc/$rq_worker_pid"; rq_worker_pid=
printf '{"classification":"SCOPED_NATIVE_RQ_WORKER_STOP","process_exited":true,"exit_code":%s,"release_authorized":false}\n' "$worker_rc" > "$out/scheduler-worker-stop.json"
exit 0
