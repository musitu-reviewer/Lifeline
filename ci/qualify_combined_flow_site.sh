#!/bin/bash
# Actual native Frappe Flow, on exact already-scanned disposable app and model images.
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
source_dir=$(mktemp -d)
cid=
trap 'if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || true; fi; rm -rf "$source_dir"' EXIT
git archive "$GITHUB_SHA" | tar -x -C "$source_dir"
chmod 0755 "$source_dir"
mkdir "$source_dir/native-evidence" "$out/native-flow"
context=()
for key in CI GITHUB_ACTIONS GITHUB_REPOSITORY GITHUB_REPOSITORY_ID GITHUB_REF RUNNER_ENVIRONMENT GITHUB_JOB GITHUB_WORKFLOW GITHUB_EVENT_NAME GITHUB_SHA GITHUB_RUN_ID GITHUB_RUN_ATTEMPT; do context+=(-e "$key=${!key}"); done
cid=$(docker create --network none --user 0 --security-opt no-new-privileges --memory 5g --cpus 2 "${context[@]}" -e LIFELINE_RUNTIME_MODE=ubuntu-combined -e LIFELINE_QUALIFICATION_MODE=flow-native -e LIFELINE_BRIDGE_UID="$(id -u)" -e LIFELINE_BRIDGE_GID="$(id -g)" --mount "type=bind,src=$source_dir,dst=/qualification,readonly" --mount "type=bind,src=$out/native-flow,dst=/qualification/native-evidence" --mount "type=bind,src=$bridge,dst=/bridge,readonly" --workdir /qualification --entrypoint /bin/bash "$app" ci/native-erpnext-smoke.sh)
test "$(docker inspect --format '{{.Image}}' "$cid")" = "$app"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$cid")" = none
test "$(docker inspect --format '{{.HostConfig.Privileged}}' "$cid")" = false
docker start -a "$cid" || true
rc=$(docker inspect --format '{{.State.ExitCode}}' "$cid")
sudo chown -R "$(id -u):$(id -g)" "$out/native-flow"
test "$rc" = 0
jq -n --arg app "$app" --arg model "$model" '{classification:"SCOPED_EXACT_PAIR_NATIVE_FLOW_NOT_RELEASE",app_image_id:$app,model_image_id:$model,app_network:"none",model_network:"none",runtime_packages_reinstalled:false,release_authorized:false}' > "$out/native-flow-identity.json"
python3 ci/verify_native_flow_site.py "$out" "$app" "$model"
