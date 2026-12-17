#!/bin/bash
# Synthetic gateway on the exact combined application image; model remains an isolated sidecar.
set -euo pipefail
umask 077
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$GITHUB_JOB" = exact_python_install
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$#" = 2 || test "$#" = 3
out=$(realpath "$1")
expected="$2"
mode=${3:-initial}
case "$mode" in
  initial) test "$out" = "$PWD/python-integration-evidence";;
  reimport) test "$out" = "$PWD/python-integration-evidence/archive-reimport-native";;
  *) exit 1;;
esac
test "$expected" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
work=$(mktemp -d)
modelcid=
trap 'if [ -n "$modelcid" ]; then docker rm -f "$modelcid" >/dev/null 2>&1 || true; fi; chmod -R u+w "$work"; rm -rf "$work"' EXIT
mkdir "$out/native-tari"
evidence="$out/native-tari"
mkdir -p "$work/source"
mkdir -m 700 "$work/bridge"
# Rebuild and scan the actual model-containing image in this runner. Do not
# reuse a previous image's security claim or mount an unscanned executable.
if [ "$mode" = initial ]; then
  bash ci/qualify_tari_runtime_security.sh --combined "$evidence/model-runtime"
else
  # The same exact model was independently scanned before its archive was
  # reimported. Preserve that provenance; do not rebuild or claim a new scan.
  prior="$PWD/python-integration-evidence/native-tari"
  python3 - "$prior" "$expected" <<'PY'
import pathlib,sys
sys.path.insert(0,"ci")
from verify_combined_evidence import verify_native_tari
verify_native_tari(pathlib.Path(sys.argv[1]).parent,sys.argv[2])
PY
  cp -a "$prior/model-runtime" "$evidence/model-runtime"
fi
modelimage=$(cat "$evidence/model-runtime/image-id.txt")
test "$modelimage" = "$(docker image inspect --format '{{.Id}}' lifeline-tari-runtime:qualification)"
if [ "$mode" = reimport ]; then
  test "$modelimage" = "$(docker image inspect --format '{{.Id}}' lifeline-tari-archive-rehearsal:qualification)"
  test "$expected" = "$(docker image inspect --format '{{.Id}}' lifeline-archive-rehearsal:qualification)"
  docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh "$modelimage" -ec 'sha256sum /opt/llama-server /model.gguf' > "$evidence/reimport-model-payload.txt"
  cmp "$evidence/model-runtime/image-payload-sha256.txt" "$evidence/reimport-model-payload.txt"
fi
cp "$evidence/model-runtime/gateway-model-build.json" "$evidence/gateway-model-build.json"
printf '%s\n' "$modelimage" > "$evidence/model-sidecar-image-id.txt"
modelcid=$(docker run -d --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec --memory 6g --cpus 2 --pids-limit 256 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$work/bridge:/bridge:rw" "$modelimage")
test "$(docker inspect --format '{{.Image}}' "$modelcid")" = "$modelimage"
docker inspect "$modelcid" | jq -e '.[0].Mounts | map(select(.Type=="bind")) | length==1 and .[0].Destination=="/bridge"' >/dev/null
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
from verify_native_tari_gateway import check_records,check_speech
from collect_release_dossier import read,require
root=pathlib.Path(sys.argv[1]);image=sys.argv[2]
admission=read(root,"native/runtime-admission.json","PREINSTALLED_COMBINED_RUNTIME")
require(admission["packages_reinstalled"] is False,"Runtime mutated")
native=check_records([json.loads(line) for line in (root/"native/native-tari-gateway.json").read_text().splitlines() if line.strip()],combined=True)
check_speech(native,(root/"native/native-speech-payload-sha256.txt").read_text())
report={"speech":"PASS_SCOPED_EXACT_PAIR","classification":"EXACT_COMBINED_APP_IMAGE_TARI_GATEWAY","app_image_id":image,"model_sidecar_image_id":(root/"model-sidecar-image-id.txt").read_text().strip(),"app_network":"none","model_network":"none","runtime_packages_reinstalled":False,"native_authority":"PASS","model_sidecar_security":"PASS_SCOPED_EXACT_MODEL_IMAGE","physical_audio":"NOT_RUN","release_authorized":False}
(root/"image-identity.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
PY
bash ci/qualify_combined_flow_pair.sh "$expected" "$modelimage" "$work/bridge" "$evidence"
bash ci/qualify_combined_flow_site.sh "$expected" "$modelimage" "$work/bridge" "$evidence"
