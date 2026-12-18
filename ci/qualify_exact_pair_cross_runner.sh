#!/bin/bash
# Exact retained pair and synthetic recovery only.
set -euo pipefail
umask 077
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REF" = refs/heads/qualification/phase1-exact-pair-cross-runner-20261218
test "$GITHUB_JOB" = exact_native_recovery
test "$GITHUB_WORKFLOW" = 'Hospitality V4 retained exact pair separate runner recovery'
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
python3 ci/github_qualification_context.py native-runtime | grep -Fx /work/bench
role="$LIFELINE_RECOVERY_ROLE"
case "$role" in source|recipient) ;; *) exit 1;; esac
test "$#" = 1
receipt=$(realpath "$1")
test "$receipt" = "$PWD/baseline-evidence/b2-runtime-retention.json"
app=$(jq -er '.app_image_id' "$receipt")
model=$(jq -er '.model_image_id' "$receipt")
test "$app" = sha256:09641d8baef86c57e0695e6d67c0dc1c4131f08025c13b1160b8a05b4d25f5b1
test "$model" = sha256:0f7dca82300f99097e0a9bb88a041a096698c3d5efaf2f98c0908b0bd2f18b58
test "$app" = "$(docker image inspect --format '{{.Id}}' "$app")"
test "$model" = "$(docker image inspect --format '{{.Id}}' "$model")"
test ! -e native-evidence
mkdir -m 700 native-evidence
out="$PWD/native-evidence"
work=$(mktemp -d "$RUNNER_TEMP/lifeline-exact-recovery.XXXXXXXX")
containers=()
cleanup() {
  for cid in "${containers[@]}"; do docker rm -f "$cid" >/dev/null 2>&1 || true; done
  case "$work" in "$RUNNER_TEMP"/lifeline-exact-recovery.*) sudo rm -rf -- "$work";; *) exit 1;; esac
}
trap cleanup EXIT
mkdir -m 755 "$work/source"
mkdir -m 700 "$work/exchange"
git archive "$GITHUB_SHA" | tar -x -C "$work/source"
rm -rf "$work/source/lifeline_hospitality"
git archive 19c495b8e5c788cd81bd2991dad1ff936eab44e827abc60c905df1954e327970 lifeline_hospitality | tar -x -C "$work/source"
mkdir "$work/source/native-evidence"
cp -a recipient-public "$work/exchange/"
mounts=(--mount "type=bind,src=$work/source,dst=/qualification,readonly" --mount "type=bind,src=$out,dst=/qualification/native-evidence" --mount "type=bind,src=$work/exchange,dst=/recovery-exchange")
if [ "$role" = recipient ]; then
  cp -a encrypted-transfer "$work/exchange/"
  key="$RUNNER_TEMP/lifeline-cross-recovery-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
  test -d "$key" && test -f "$key/recipient.key"
  mounts+=(--mount "type=bind,src=$key,dst=/recovery-private/lifeline-cross-recovery-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT,readonly")
fi
context=()
for key in CI GITHUB_ACTIONS GITHUB_REPOSITORY GITHUB_REPOSITORY_ID GITHUB_REF RUNNER_ENVIRONMENT GITHUB_JOB GITHUB_WORKFLOW GITHUB_EVENT_NAME GITHUB_SHA GITHUB_RUN_ID GITHUB_RUN_ATTEMPT RUNNER_NAME LIFELINE_RECOVERY_ROLE LIFELINE_RUNTIME_MODE LIFELINE_QUALIFICATION_MODE; do context+=(-e "$key=${!key}"); done
printf '{"classification":"CROSS_RUNNER_RECOVERY_CONTEXT","commit":"%s","run":"%s","attempt":"%s","role":"%s","release_authorized":false}\n' "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$role" > "$out/context.json"
cid=$(docker create --network none --hostname "$(hostname)" --user 0 --security-opt no-new-privileges --memory 5g --cpus 2 "${context[@]}" -e GITHUB_WORKSPACE=/recovery-exchange -e RUNNER_TEMP=/recovery-private "${mounts[@]}" --workdir /qualification --entrypoint /bin/bash "$app" ci/native-erpnext-smoke.sh)
containers+=("$cid")
test "$(docker inspect --format '{{.Image}}' "$cid")" = "$app"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$cid")" = none
test "$(docker inspect --format '{{.HostConfig.Privileged}}' "$cid")" = false
docker start -a "$cid"
test "$(docker inspect --format '{{.State.ExitCode}}' "$cid")" = 0
sudo chown -R "$(id -u):$(id -g)" "$out"
jq -e '.classification=="PREINSTALLED_COMBINED_RUNTIME" and .packages_reinstalled==false' "$out/runtime-admission.json" >/dev/null
if [ "$role" = source ]; then
  test ! -e encrypted-transfer
  sudo chown -R "$(id -u):$(id -g)" "$work/exchange/encrypted-transfer"
  mv "$work/exchange/encrypted-transfer" "$PWD/"
  test "$(find encrypted-transfer -maxdepth 1 -type f | wc -l)" = 2
fi
printf '%s\n' "$cid" > "$out/app-container-id.txt"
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
model_probe "$model" "$out" "$work/bridge"
python3 - "$receipt" "$out" "$role" <<'PY'
import hashlib,json,os,pathlib,socket,sys
p=pathlib.Path(sys.argv[2]);r=json.loads(pathlib.Path(sys.argv[1]).read_text());role=sys.argv[3]
transfer=json.loads((p/("source-transfer.json" if role=="source" else "recipient-restore.json")).read_text())
runner=hashlib.sha256((os.environ["RUNNER_NAME"]+"\0"+socket.gethostname()).encode()).hexdigest()
assert transfer[role+"_runner"]==runner
model=json.loads((p/"model-inference.json").read_text())
assert model["startup"]=="PASS" and model["labels"]==["A","D","N"]
report={k:r[k] for k in ("app_image_id","model_image_id","snapshot_id","package_sha256")}
report.update(classification="SCOPED_EXACT_PAIR_CROSS_RUNNER_PHASE",role=role,runner_fingerprint=runner,archive_identity="PASS",original_images_absent_before_load=True,app_container_id=(p/"app-container-id.txt").read_text().strip(),model_container_id=(p/"model-container-id.txt").read_text().strip(),network="none",runtime_packages_reinstalled=False,model_inference="PASS",release_authorized=False)
(p/"exact-pair-phase.json").write_text(json.dumps(report,sort_keys=True)+"\n")
PY
