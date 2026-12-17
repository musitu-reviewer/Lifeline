# Guarded synthetic native Flow fixture, same fixed isolated sidecar socket.
test "${LIFELINE_QUALIFICATION_MODE:-}" = flow-native
test "$runtime_mode" = ubuntu-combined
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$GITHUB_REPOSITORY_ID" = 1498891738
test -S /bridge/llama.sock
[[ "$LIFELINE_BRIDGE_UID" =~ ^[1-9][0-9]*$ ]]
[[ "$LIFELINE_BRIDGE_GID" =~ ^[1-9][0-9]*$ ]]
test "$LIFELINE_BRIDGE_UID" -ge 1000 && test "$LIFELINE_BRIDGE_GID" -ge 1000
setpriv --reuid="$LIFELINE_BRIDGE_UID" --regid="$LIFELINE_BRIDGE_GID" --clear-groups --no-new-privs env -i HOME=/tmp PATH=/usr/bin:/bin socat TCP-LISTEN:8088,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/bridge/llama.sock > "$tmp/flow-proxy.log" 2>&1 & 
tari_proxy_pid=$!
cp "$repo/ci/native_durability.py" "$repo/ci/github_qualification_context.py" "$tmp/"
chmod 644 "$tmp/native_durability.py" "$tmp/github_qualification_context.py"
mkdir "$tmp/durable"; chown "$frappe_uid:$frappe_gid" "$tmp/durable"; chmod 700 "$tmp/durable"
as_frappe env/bin/python "$tmp/native_durability.py" --sites-path "$bench_dir/sites" --state "$tmp/durable/durability-state.json" --phase record > "$out/native-flow-financial-fixture.json"
cp "$repo/ci/native_flow_site.py" "$repo/ci/github_qualification_context.py" "$tmp/"
chmod 644 "$tmp/native_flow_site.py" "$tmp/github_qualification_context.py"
as_frappe env/bin/python "$tmp/native_flow_site.py" --report "$tmp/durable/native-flow-site.json" > "$tmp/flow-private-diagnostics.log" 2>&1
# Publish only the dedicated receipt after the native process succeeds.
test -s "$tmp/durable/native-flow-site.json"
python3 -m json.tool "$tmp/durable/native-flow-site.json" > "$out/native-flow-site.json"
kill -TERM "$tari_proxy_pid"; wait "$tari_proxy_pid" || true; tari_proxy_pid=
