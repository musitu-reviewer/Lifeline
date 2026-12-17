#!/bin/bash
# Only an already-scanned, disposable cumulative image pair. No live data/tools.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$GITHUB_JOB" = exact_python_install
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$#" = 4
app="$1"; model="$2"; bridge=$(realpath "$3"); out=$(realpath "$4")
test "$app" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
test "$model" = "$(docker image inspect --format '{{.Id}}' lifeline-tari-runtime:qualification)"
test -S "$bridge/llama.sock"
test "$model" = "$(cat "$out/model-runtime/image-id.txt")"
jq -e --arg id "$model" '.image_id==$id and .model_image_security_gate==true and .release_authorized==false' "$out/model-runtime/report.json" >/dev/null
docker run --rm --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec,mode=1777 --memory 4g --cpus 2 --pids-limit 256 \
  --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges \
  -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$bridge,dst=/bridge,readonly" \
  --mount "type=bind,src=$PWD/ci/qualify_flow_tenant_session.py,dst=/probe/flow.py,readonly" \
  --entrypoint /bin/sh "$app" -ec '
    test "$(id -u)" != 0
    socat TCP-LISTEN:8088,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/bridge/llama.sock >/tmp/flow-model-proxy.log 2>&1 &
    proxy=$!
    trap "kill $proxy 2>/dev/null || true" EXIT
    /work/qualified-venv/bin/python -c "import httpx,time
for _ in range(20):
    try:
        if httpx.get(\"http://127.0.0.1:8088/health\",timeout=1,trust_env=False).status_code==200: break
    except httpx.HTTPError: pass
    time.sleep(.25)
else: raise SystemExit(\"Local model unavailable\")"
    /work/qualified-venv/bin/python /probe/flow.py local --combined
  ' > "$out/flow-session-report.json"
python3 - "$out" "$app" "$model" <<'PY'
import json,pathlib,sys
sys.path.insert(0,'ci')
from verify_flow_exact_pair import check
out=pathlib.Path(sys.argv[1])
identity={'classification':'SCOPED_EXACT_IMAGE_PAIR_FLOW_NOT_RELEASE','app_image_id':sys.argv[2],
          'model_image_id':sys.argv[3],'app_network':'none','model_network':'none',
          'runtime_packages_reinstalled':False,'release_authorized':False}
report=json.loads((out/'flow-session-report.json').read_text())
check(identity,report,sys.argv[2],sys.argv[3])
(out/'flow-exact-pair.json').write_text(json.dumps(identity,indent=2)+'\n')
PY
