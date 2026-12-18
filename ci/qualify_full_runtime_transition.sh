#!/bin/bash
# Execute three complete immutable runtime transitions on an exclusive
# synthetic hosted runner. Both archive pairs must have been qualified and
# authenticated separately before this script; no external storage writes.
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
test "$#" = 7
prior_receipt=$(realpath "$1"); prior_accept=$(realpath "$2"); prior_recovery=$(realpath "$3")
target_receipt=$(realpath "$4"); target_accept=$(realpath "$5"); target_recovery=$(realpath "$6")
out=$(realpath "$7")
test "$out" = "$PWD/python-integration-evidence/full-runtime-transition"
test -d "$out" && test -z "$(ls -A "$out")"
# Read exact pair identities only after validating both independently
# authenticated archive reports and accepted original runtime rehearsals.
python3 - "$prior_receipt" "$prior_accept" "$prior_recovery" "$target_receipt" "$target_accept" "$target_recovery" > "$out/pair-admission.json" <<'PY'
import json,sys,pathlib,os
sys.path.insert(0,"ci")
from full_runtime_rollback_gate import qualify,require
def load(path):
    p=pathlib.Path(path)
    require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=4*1024*1024,"Invalid transition evidence file")
    return json.loads(p.read_text())
p,pa,pr,t,ta,tr=map(load,sys.argv[1:])
pi=qualify(p,pa,pr);ti=qualify(t,ta,tr,allow_local=True)
require(t["classification"]=="SCOPED_ENCRYPTED_RUNTIME_PAIR_RETENTION_NOT_RELEASE","Target must remain local in this 10 GB rehearsal")
require(t["source_commit"]==os.environ["GITHUB_SHA"] and p["source_commit"]!=t["source_commit"] and pi[0]!=ti[0],"Distinct exact current and retained prior runtime required")
require(p["snapshot_id"]!=t["snapshot_id"] and p["package_sha256"]!=t["package_sha256"],"Distinct authenticated packages required")
print(json.dumps({"classification":"SCOPED_RUNTIME_TRANSITION_PAIR_ADMISSION_NOT_RELEASE","prior_commit":p["source_commit"],"target_commit":t["source_commit"],"prior_app":pi[0],"prior_model":pi[1],"target_app":ti[0],"target_model":ti[1],"target_custody":"LOCAL_ENCRYPTED_REHEARSAL_ONLY","release_authorized":False}))
PY
prior_commit=$(jq -er '.prior_commit' "$out/pair-admission.json")
prior_app=$(jq -er '.prior_app' "$out/pair-admission.json")
prior_model=$(jq -er '.prior_model' "$out/pair-admission.json")
target_app=$(jq -er '.target_app' "$out/pair-admission.json")
target_model=$(jq -er '.target_model' "$out/pair-admission.json")
git cat-file -e "$prior_commit^{commit}"
for image in "$prior_app" "$prior_model" "$target_app" "$target_model"; do
  test "$image" = "$(docker image inspect --format '{{.Id}}' "$image")"
  test -z "$(docker ps -aq --filter "ancestor=$image")"
done
work=$(mktemp -d "$RUNNER_TEMP/lifeline-full-transition.XXXXXXXX")
containers=()
cleanup() {
  for cid in "${containers[@]}"; do docker rm -f "$cid" >/dev/null 2>&1 || true; done
  case "$work" in "$RUNNER_TEMP"/lifeline-full-transition.*) sudo rm -rf -- "$work";; *) exit 1;; esac
}
trap cleanup EXIT
mkdir -m 0755 "$work/current" "$work/prior"
git archive "$GITHUB_SHA" | tar -x -C "$work/current"
git archive "$GITHUB_SHA" | tar -x -C "$work/prior"
# Keep the current reviewed qualification harness, but use the exact
# previously admitted application source in the prior runtime. The native
# fixture independently compares every installed application byte.
rm -rf "$work/prior/lifeline_hospitality"
git archive "$prior_commit" lifeline_hospitality | tar -x -C "$work/prior"
mkdir "$work/current/native-evidence" "$work/prior/native-evidence"
context=()
for key in CI GITHUB_ACTIONS GITHUB_REPOSITORY GITHUB_REPOSITORY_ID GITHUB_REF RUNNER_ENVIRONMENT GITHUB_JOB GITHUB_WORKFLOW GITHUB_EVENT_NAME GITHUB_SHA GITHUB_RUN_ID GITHUB_RUN_ATTEMPT; do context+=(-e "$key=${!key}"); done
model_probe() {
  local image="$1" phase="$2" bridge="$3" cid
  mkdir -m 700 "$bridge"
  cid=$(docker run -d --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec --memory 6g --cpus 2 --pids-limit 256 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$bridge:/bridge:rw" "$image")
  containers+=("$cid")
  test "$(docker inspect --format '{{.Image}}' "$cid")" = "$image"
  test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$cid")" = none
  test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$cid")" = true
  test "$(docker inspect --format '{{.HostConfig.Privileged}}' "$cid")" = false
  for _ in $(seq 1 180); do
    test "$(docker inspect --format '{{.State.Running}}' "$cid")" = true
    [ -S "$bridge/llama.sock" ] && break
    sleep 1
  done
  test -S "$bridge/llama.sock"
  docker exec -i "$cid" python3.14 - <<'MODEL' > "$phase/model-inference.json"
import http.client,json,time
def probe(prompt,timeout):
    body=json.dumps({"messages":[{"role":"system","content":"Classify current hotel reception read requests: A for rooms available now, D for currently overdue stays, N for all other requests or any action. Return only the JSON string label."},{"role":"user","content":prompt}],"temperature":0,"max_tokens":8,"stream":False,"chat_template_kwargs":{"enable_thinking":False},"response_format":{"type":"json_object","schema":{"type":"string","enum":["A","D","N"]}}}).encode("ascii")
    t=time.monotonic();c=http.client.HTTPConnection("127.0.0.1",8088,timeout=timeout)
    try:
        c.request("POST","/v1/chat/completions",body=body,headers={"Content-Type":"application/json"})
        r=c.getresponse();assert r.status==200;raw=r.read(16385);assert len(raw)<=16384
        return json.loads(json.loads(raw)["choices"][0]["message"]["content"]),round((time.monotonic()-t)*1000,3)
    finally:c.close()
label,start=probe("Display the rooms currently free for guests.",30)
assert label=="A" and start<=30000
rows=[probe(q,5) for q in ("Which rooms are available now?","Which occupied stays are overdue?","Process a refund for this payment.")]
assert [r[0] for r in rows]==["A","D","N"] and all(r[1]<=5000 for r in rows)
print(json.dumps({"classification":"SCOPED_TRANSITION_MODEL_INFERENCE_NOT_RELEASE","startup":"PASS","labels":[r[0] for r in rows],"request_latency_ms":[r[1] for r in rows],"release_authorized":False}))
MODEL
  docker rm -f "$cid" >/dev/null
  printf '%s\n' "$cid" > "$phase/model-container-id.txt"
}
run_phase() {
  local scenario="$1" role="$2" app="$3" model="$4" source="$5" state="$6" keys="$7" phase="$8" mode expected cid rc
  mkdir "$phase"
  mode=readonly
  if [ "$role" = prior ]; then mode=rw; fi
  local mount_state="type=bind,src=$state,dst=/transition-state"
  local mount_key="type=bind,src=$keys,dst=/transition-key"
  if [ "$mode" = readonly ]; then mount_state+=",readonly"; mount_key+=",readonly"; fi
  cid=$(docker create --network none --user 0 --security-opt no-new-privileges --memory 5g --cpus 2 "${context[@]}" \
    -e LIFELINE_RUNTIME_MODE=ubuntu-combined -e "LIFELINE_QUALIFICATION_MODE=full-transition-$role" \
    -e "LIFELINE_TRANSITION_ROLE=$role" -e "LIFELINE_UPGRADE_SCENARIO=$scenario" \
    -e "LIFELINE_PRIOR_IMAGE=$prior_app" -e "LIFELINE_TARGET_IMAGE=$target_app" \
    --mount "type=bind,src=$source,dst=/qualification,readonly" \
    --mount "type=bind,src=$phase,dst=/qualification/native-evidence" \
    --mount "$mount_state" --mount "$mount_key" \
    --workdir /qualification --entrypoint /bin/bash "$app" ci/native-erpnext-smoke.sh)
  containers+=("$cid")
  test "$(docker inspect --format '{{.Image}}' "$cid")" = "$app"
  test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$cid")" = none
  test "$(docker inspect --format '{{.HostConfig.Privileged}}' "$cid")" = false
  docker start -a "$cid" || true
  rc=$(docker inspect --format '{{.State.ExitCode}}' "$cid")
  test "$(docker inspect --format '{{.State.Running}}' "$cid")" = false
  expected=0
  if [ "$role" = target ]; then
    case "$scenario" in failed-post-migration) expected=86;; interrupted-post-migration) expected=143;; esac
  fi
  test "$rc" = "$expected"
  sudo chown -R "$(id -u):$(id -g)" "$phase"
  jq -e --arg role "$role" --arg scenario "$scenario" --argjson rc "$rc" '.classification=="SCOPED_NATIVE_TRANSITION_CONTAINER_PHASE_NOT_RELEASE" and .role==$role and .scenario==$scenario and .upgrade_exit==$rc and .release_authorized==false' "$phase/transition-phase.json" >/dev/null
  jq -e '.classification=="PREINSTALLED_COMBINED_RUNTIME" and .packages_reinstalled==false' "$phase/runtime-admission.json" >/dev/null
  printf '%s\n' "$cid" > "$phase/app-container-id.txt"
  # Run the real model separately to stay within hosted runner memory.
  model_probe "$model" "$phase" "$work/bridge-$scenario-$role"
}
for scenario in success failed-post-migration interrupted-post-migration; do
  mkdir "$out/$scenario"
  state="$work/state-$scenario"; keys="$work/key-$scenario"
  mkdir -m 700 "$state" "$keys"
  run_phase "$scenario" prior "$prior_app" "$prior_model" "$work/prior" "$state" "$keys" "$out/$scenario/prior"
  run_phase "$scenario" target "$target_app" "$target_model" "$work/current" "$state" "$keys" "$out/$scenario/target"
  run_phase "$scenario" rollback "$prior_app" "$prior_model" "$work/prior" "$state" "$keys" "$out/$scenario/rollback"
  # No runtime transition is allowed to upload the synthetic state/key.
  sudo rm -rf -- "$state" "$keys"
  for role in prior target rollback; do
    cid=$(cat "$out/$scenario/$role/app-container-id.txt")
    test "$(docker inspect --format '{{.State.Running}}' "$cid")" = false
    docker rm "$cid" >/dev/null
  done
done
python3 - "$out" "$prior_receipt" "$target_receipt" <<'PY'
import json,pathlib,sys
root=pathlib.Path(sys.argv[1]);prior,target=[json.loads(pathlib.Path(x).read_text()) for x in sys.argv[2:]]
pair=json.loads((root/"pair-admission.json").read_text())
rows=[]
for scenario in ("success","failed-post-migration","interrupted-post-migration"):
    phases={};reports={}
    for role in ("prior","target","rollback"):
        d=root/scenario/role
        r=json.loads((d/"transition-phase.json").read_text())
        m=json.loads((d/"model-inference.json").read_text())
        assert m["startup"]=="PASS" and m["labels"]==["A","D","N"] and m["release_authorized"] is False
        reports[role]=r
        which="target" if role=="target" else "prior"
        phases[role]={"app_image_id":pair[which+"_app"],"model_image_id":pair[which+"_model"],"app_container_id":(d/"app-container-id.txt").read_text().strip(),"model_container_id":(d/"model-container-id.txt").read_text().strip(),"runtime_packages_reinstalled":False,"network":"none","native_ledger_sha256":r["native_ledger_sha256"],"attachment_manifest_sha256":r["attachment_manifest_sha256"],"identical_replays":r["identical_replays"],"duplicate_records":r["duplicate_records"],"shift_difference_minor":r["shift_difference_minor"],"model_inference":"PASS","release_authorized":False}
    t=reports["target"];code=t["upgrade_exit"]
    assert t["migration"]=="PASS" and code=={"success":0,"failed-post-migration":86,"interrupted-post-migration":143}[scenario]
    assert (root/scenario/"target"/"controlled-failure.txt").exists()==(code==86)
    assert (root/scenario/"target"/"interrupted-checkpoint.txt").exists()==(code==143)
    rows.append({"classification":"SCOPED_NATIVE_FULL_RUNTIME_TRANSITION_NOT_RELEASE","scenario":scenario,"prior_snapshot_id":prior["snapshot_id"],"target_snapshot_id":target["snapshot_id"],"prior_package_sha256":prior["package_sha256"],"target_package_sha256":target["package_sha256"],"migration":"PASS","upgrade_exit":code,"controlled_failure":code==86,"interrupted":code==143,"interrupted_worker_exit":143 if code==143 else None,"encrypted_pre_upgrade_backup_sha256":reports["prior"]["ciphertext_sha256"],"target_restored_backup_sha256":t["ciphertext_sha256"],"rollback_restored_backup_sha256":reports["rollback"]["ciphertext_sha256"],"rollback_fresh_schema":reports["rollback"]["fresh_schema"],"target_fresh_schema":t["fresh_schema"],"source_preserved_offline":True,"phases":phases,"release_authorized":False})
(root/"scenarios.json").write_text(json.dumps(rows,indent=2)+"\n")
PY
python3 ci/full_runtime_rollback_gate.py "$prior_receipt" "$prior_accept" "$prior_recovery" "$target_receipt" "$target_accept" "$target_recovery" "$out/scenarios.json" | tee "$out/rollback-verification.json"
