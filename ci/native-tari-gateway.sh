# Sourced only by the guarded disposable native application harness.
test "${LIFELINE_QUALIFICATION_MODE:-}" = tari-gateway
case "$runtime_mode" in
  publisher) test "$GITHUB_WORKFLOW" = 'Hospitality V4 isolated native Tari gateway';;
  ubuntu-combined) test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration';;
  *) exit 1;;
esac
test "$GITHUB_REPOSITORY_ID" = 1498891738
test -S /bridge/llama.sock
[[ "$LIFELINE_BRIDGE_UID" =~ ^[1-9][0-9]*$ ]]
[[ "$LIFELINE_BRIDGE_GID" =~ ^[1-9][0-9]*$ ]]
test "$LIFELINE_BRIDGE_UID" -ge 1000 && test "$LIFELINE_BRIDGE_GID" -ge 1000
# No host network or published port; only the fixed isolated Unix socket.
setpriv --reuid="$LIFELINE_BRIDGE_UID" --regid="$LIFELINE_BRIDGE_GID" --clear-groups --no-new-privs env -i HOME=/tmp PATH=/usr/bin:/bin socat TCP-LISTEN:8088,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/bridge/llama.sock > "$tmp/tari-proxy.log" 2>&1 &
tari_proxy_pid=$!
cp "$repo/ci/native_tari_gateway.py" "$repo/ci/github_qualification_context.py" "$tmp/"
chmod 644 "$tmp/native_tari_gateway.py" "$tmp/github_qualification_context.py"
if [ "$runtime_mode" = ubuntu-combined ]; then
  cp "$repo/ci/native_reasoning_speech.py" "$repo/ci/voice_input.py" "$repo/ci/voice_output.py" "$tmp/"
  chmod 644 "$tmp/native_reasoning_speech.py" "$tmp/voice_input.py" "$tmp/voice_output.py"
  as_frappe sh -ec 'cd /opt/lifeline-voice; sha256sum -c SHA256SUMS >&2; sha256sum /opt/lifeline-voice/whisper-cli /opt/lifeline-voice/small.en.bin /usr/bin/espeak-ng /usr/bin/ffmpeg' > "$out/native-speech-payload-sha256.txt"
fi
as_frappe env/bin/python "$tmp/native_tari_gateway.py" --sites-path "$bench_dir/sites" | tee "$out/native-tari-gateway.json"
kill -TERM "$tari_proxy_pid"; wait "$tari_proxy_pid" || true; tari_proxy_pid=
