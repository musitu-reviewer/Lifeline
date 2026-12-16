#!/bin/bash
# Synthetic gateway on the exact combined application image; model remains an isolated sidecar.
set -euo pipefail
umask 077
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$GITHUB_JOB" = exact_python_install
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$#" = 2
out=$(realpath "$1")
expected="$2"
test "$out" = "$PWD/python-integration-evidence"
test "$expected" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
work=$(mktemp -d)
modelcid=
trap 'if [ -n "$modelcid" ]; then docker rm -f "$modelcid" >/dev/null 2>&1 || true; fi; chmod -R u+w "$work"; rm -rf "$work"' EXIT
mkdir "$out/native-tari"
evidence="$out/native-tari"
mkdir -p "$work/model-work" "$work/source"
mkdir -m 700 "$work/bridge"
docker build --platform linux/amd64 -f ci/Dockerfile.tari-models -t lifeline-tari-models:qualification ci
docker build --platform linux/amd64 -f ci/Dockerfile.tari-gateway-model -t lifeline-tari-gateway-model:qualification ci
docker image inspect --format '{{.Id}}' lifeline-tari-gateway-model:qualification > "$evidence/model-sidecar-image-id.txt"
common=(--rm --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -e HOME=/work -v "$work/model-work:/work:rw" -v "$PWD/ci/tari_models.py:/probe/tari_models.py:ro" -v "$PWD/ci/tari_gateway_model.py:/probe/model.py:ro" -w /work --entrypoint /usr/bin/python3.14)
rc=0
docker run "${common[@]}" lifeline-tari-gateway-model:qualification /probe/model.py acquire || rc=$?
if [ "$rc" = 0 ]; then docker run --network none "${common[@]}" lifeline-tari-gateway-model:qualification /probe/model.py build || rc=$?; fi
if [ -d "$work/model-work/evidence" ]; then cp -a "$work/model-work/evidence/." "$evidence/"; fi
test "$rc" = 0
modelcid=$(docker run -d --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec --memory 6g --cpus 2 --pids-limit 256 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$work/model-work/llama.cpp/build/bin/llama-server:/opt/llama-server:ro" -v "$work/model-work/models/Qwen3.5-4B-Q4_K_M.gguf:/model.gguf:ro" -v "$work/bridge:/bridge:rw" -v "$PWD/ci/tari-gateway-sidecar.sh:/sidecar.sh:ro" --entrypoint /bin/bash lifeline-tari-gateway-model:qualification /sidecar.sh)
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$modelcid")" = none
test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$modelcid")" = true
test "$(docker inspect --format '{{.HostConfig.Privileged}}' "$modelcid")" = false
for _ in $(seq 1 180); do
  test "$(docker inspect --format '{{.State.Running}}' "$modelcid")" = true
  [ -S "$work/bridge/llama.sock" ] && break
  sleep 1
done
test -S "$work/bridge/llama.sock"
git archive "$GITHUB_SHA" | tar -x -C "$work/source"
chmod 0755 "$work/source"
mkdir "$work/source/native-evidence" "$evidence/native"
context=()
for key in CI GITHUB_ACTIONS GITHUB_REPOSITORY GITHUB_REPOSITORY_ID GITHUB_REF RUNNER_ENVIRONMENT GITHUB_JOB GITHUB_WORKFLOW GITHUB_EVENT_NAME GITHUB_SHA GITHUB_RUN_ID GITHUB_RUN_ATTEMPT; do context+=(-e "$key=${!key}"); done
appcid=$(docker create --network none --user 0 --security-opt no-new-privileges --memory 5g --cpus 2 "${context[@]}" -e LIFELINE_RUNTIME_MODE=ubuntu-combined -e LIFELINE_QUALIFICATION_MODE=tari-gateway -e LIFELINE_BRIDGE_UID="$(id -u)" -e LIFELINE_BRIDGE_GID="$(id -g)" --mount "type=bind,src=$work/source,dst=/qualification,readonly" --mount "type=bind,src=$evidence/native,dst=/qualification/native-evidence" --mount "type=bind,src=$work/bridge,dst=/bridge,readonly" --workdir /qualification --entrypoint /bin/bash "$expected" ci/native-erpnext-smoke.sh)
test "$(docker inspect --format '{{.Image}}' "$appcid")" = "$expected"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$appcid")" = none
test "$(docker inspect --format '{{.HostConfig.Privileged}}' "$appcid")" = false
trap 'docker rm -f "$appcid" "$modelcid" >/dev/null 2>&1 || true; chmod -R u+w "$work"; rm -rf "$work"' EXIT
docker start -a "$appcid" || true
rc=$(docker inspect --format '{{.State.ExitCode}}' "$appcid")
sudo chown -R "$(id -u):$(id -g)" "$evidence/native"
test "$rc" = 0
python3 - "$evidence" "$expected" <<'PY'
import json,pathlib,sys
sys.path.insert(0,"ci")
from verify_native_tari_gateway import check_records
from collect_release_dossier import read,require
root=pathlib.Path(sys.argv[1]);image=sys.argv[2]
admission=read(root,"native/runtime-admission.json","PREINSTALLED_COMBINED_RUNTIME")
require(admission["packages_reinstalled"] is False,"Runtime mutated")
native=check_records([json.loads(line) for line in (root/"native/native-tari-gateway.json").read_text().splitlines() if line.strip()],combined=True)
report={"classification":"EXACT_COMBINED_APP_IMAGE_TARI_GATEWAY","app_image_id":image,"model_sidecar_image_id":(root/"model-sidecar-image-id.txt").read_text().strip(),"app_network":"none","model_network":"none","runtime_packages_reinstalled":False,"native_authority":"PASS","model_sidecar_security":"NOT_RUN","physical_audio":"NOT_RUN","release_authorized":False}
(root/"image-identity.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
PY
