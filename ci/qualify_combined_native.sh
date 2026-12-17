#!/bin/bash
# Exercise the exact locally built image in an ephemeral network-disabled container.
set -euo pipefail
umask 077
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_JOB" = exact_python_install
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$#" = 2 || test "$#" = 3
mode=${3:-financial}
case "$mode" in
  financial) evidence_dir=native-financial; result=native-runtime-result.json; classification=EXACT_COMBINED_IMAGE_NATIVE_FINANCIAL_QUALIFICATION;;
  scheduler-lifecycle) evidence_dir=native-scheduler; result=scheduler-runtime-result.json; classification=EXACT_COMBINED_IMAGE_NATIVE_SCHEDULER_QUALIFICATION;;
  banking-reconciliation) evidence_dir=native-banking; result=banking-runtime-result.json; classification=EXACT_COMBINED_IMAGE_NATIVE_BANKING_QUALIFICATION;;
  *) exit 1;;
esac
out=$(realpath "$1")
expected="$2"
test -d "$out" && test "$expected" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
mkdir "$out/$evidence_dir"
native="$out/$evidence_dir"
test -z "$(ls -A "$native")"
# Stage only tracked source in an isolated scratch directory. Pre-create
# the child mount point before mounting the parent read-only. Never expose
# the checkout metadata or credentials to the fixture.
source_dir=$(mktemp -d)
trap 'rm -rf "$source_dir"' EXIT
git archive "$GITHUB_SHA" | tar -x -C "$source_dir"
# Only the tracked public source is staged here; no checkout credentials.
# The entire mount remains read-only to all container processes.
chmod 0755 "$source_dir"
mkdir "$source_dir/native-evidence"
context=()
for key in CI GITHUB_ACTIONS GITHUB_REPOSITORY GITHUB_REPOSITORY_ID GITHUB_REF RUNNER_ENVIRONMENT GITHUB_JOB GITHUB_WORKFLOW GITHUB_EVENT_NAME GITHUB_SHA GITHUB_RUN_ID GITHUB_RUN_ATTEMPT; do context+=(-e "$key=${!key}"); done
export LIFELINE_RUNTIME_MODE=ubuntu-combined
python3 ci/github_qualification_context.py native-runtime
# Root only provisions disposable local database directories; the shared
# harness drops privileges for all application commands. No host networking,
# published ports, privileged mode, live data, or external credentials.
rc=0
docker run --rm --network none --user 0 --security-opt no-new-privileges \
  "${context[@]}" -e LIFELINE_RUNTIME_MODE=ubuntu-combined -e "LIFELINE_QUALIFICATION_MODE=$mode" \
  --mount "type=bind,src=$source_dir,dst=/qualification,readonly" \
  --mount "type=bind,src=$native,dst=/qualification/native-evidence" \
  --workdir /qualification --entrypoint /bin/bash "$expected" \
  ci/native-erpnext-smoke.sh || rc=$?
sudo chown -R "$(id -u):$(id -g)" "$native"
python3 - "$out/$result" "$expected" "$rc" "$classification" <<'PY'
import json,sys,pathlib
r={"classification":sys.argv[4],"image_id":sys.argv[2],"native_exit":int(sys.argv[3]),"network":"none","runtime_packages_reinstalled":False,"release_authorized":False}
pathlib.Path(sys.argv[1]).write_text(json.dumps(r,indent=2)+"\n")
print(json.dumps(r))
PY
exit "$rc"
