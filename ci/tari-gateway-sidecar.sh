#!/bin/bash
# Only the model and synthetic local socket are visible in this container.
set -euo pipefail
test "$(id -u)" != 0
test "$(id -g)" != 0
test -f /model.gguf && test -x /opt/llama-server
test ! -e /bridge/llama.sock
/opt/llama-server -m /model.gguf --alias lifeline-local --host 127.0.0.1 --port 8088 -c 2048 -t 2 --parallel 1 --reasoning off --reasoning-budget 0 >/tmp/tari-server.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
python3.14 - <<'PY'
import http.client,time
stop=time.monotonic()+180
while time.monotonic()<stop:
    c=http.client.HTTPConnection("127.0.0.1",8088,timeout=2)
    try:
        c.request("GET","/health")
        r=c.getresponse();status=r.status;r.read(4096)
        if status==200:break
    except (OSError,http.client.HTTPException):pass
    finally:c.close()
    time.sleep(1)
else:raise SystemExit("Local model not ready")
PY
kill -0 "$pid"
# This isolated fixture forwards only to its own fixed loopback service.
# There is no external network, app filesystem, DB or API credential mount.
socat UNIX-LISTEN:/bridge/llama.sock,fork,mode=0600 TCP:127.0.0.1:8088
