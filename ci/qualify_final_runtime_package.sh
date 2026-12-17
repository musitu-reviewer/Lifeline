#!/bin/bash
# Exact accepted synthetic image archive rehearsal; no customer deployment.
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
test "$#" = 2 || test "$#" = 3
out=$(realpath "$1")
expected="$2"
handoff=${3:-}
if [ -n "$handoff" ]; then
  python3 - "$handoff" "$PWD" <<'PY'
import pathlib,sys
sys.path.insert(0,"ci")
from archive_handoff import private_directory,require
p=private_directory(sys.argv[1]); workspace=pathlib.Path(sys.argv[2]).resolve()
require(not p.is_relative_to(workspace) and not workspace.is_relative_to(p) and not any(p.iterdir()),"Private handoff must be empty and outside the CI checkout/artifact tree")
PY
fi
test "$out" = "$PWD/python-integration-evidence"
test "$expected" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
work=$(mktemp -d)
modelcid=
app_tag=lifeline-archive-rehearsal:qualification
model_tag=lifeline-tari-archive-rehearsal:qualification
cleanup() {
  if [ -n "$modelcid" ]; then docker rm -f "$modelcid" >/dev/null 2>&1 || true; fi
  docker image rm "$app_tag" "$model_tag" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT
python3 ci/verify_combined_evidence.py "$out" > "$work/combined-verification.json"
cp "$out/SHA256SUMS" "$work/accepted-evidence-SHA256SUMS"
# Only exact scanned image identities are eligible. The model must be the
# same sidecar that actually served the accepted native gateway.
model=$(jq -er '.model_sidecar_image_id' "$out/native-tari/image-identity.json")
test "$model" = "$(cat "$out/native-tari/model-runtime/image-id.txt")"
test "$model" = "$(docker image inspect --format '{{.Id}}' lifeline-tari-runtime:qualification)"
# Verify both SBOMs before archive rehearsal mutates the evidence directory.
python3 -m unittest discover -s ci -p test_runtime_license_pair.py
python3 ci/runtime_license_pair.py "$out" "$expected" "$model" "$work/paired-license-inventory.json"
rehearse_archive() {
  local image="$1" tag="$2" prefix="$3" source_tag="$4"
  local archive="$work/$prefix.tar.gz"
  # This is an exclusive synthetic runner. Refuse to touch an image that
  # has additional tags, registry digests or any dependent containers.
  test "$image" = "$(docker image inspect --format '{{.Id}}' "$source_tag")" || return 1
  docker image inspect --format '{{json .RepoTags}}' "$image" | jq -e --arg t "$source_tag" '. == [$t]' >/dev/null || return 1
  docker image inspect --format '{{json .RepoDigests}}' "$image" | jq -e '(. // []) | length == 0' >/dev/null || return 1
  test -z "$(docker ps -aq --filter "ancestor=$image")" || return 1
  if docker image inspect "$tag" >/dev/null 2>&1; then return 1; fi
  docker tag "$image" "$tag" || return 1
  docker save "$tag" | gzip -n > "$archive" || return 1
  gzip -t "$archive" || return 1
  sha256sum "$archive" > "$work/$prefix.sha256" || return 1
  stat -c '%s' "$archive" > "$work/$prefix.bytes" || return 1
  # Independently prove config and ordered uncompressed layer identities before removing the image.
  python3 ci/verify_delivery_image_archive.py "$archive" "$image" > "$out/$prefix-content-identity.json" || return 1
  sha256sum -c "$work/$prefix.sha256" || return 1
  # Remove both exact local tags, without force or broader pruning.
  # The archive cannot pass by merely reattaching a tag to an image
  # that remained registered in the daemon throughout the rehearsal.
  docker image rm "$tag" "$source_tag" || return 1
  docker info --format '{{.ServerVersion}}' >/dev/null || return 1
  if docker image inspect "$image" >/dev/null 2>&1; then
    echo 'Archive rehearsal image remains registered' >&2
    return 1
  fi
  printf '%s\n' "$image" > "$work/$prefix.absent-before-load"
  sha256sum -c "$work/$prefix.sha256" || return 1
  gzip -dc "$archive" | docker load || return 1
  test "$image" = "$(docker image inspect --format '{{.Id}}' "$tag")" || return 1
  sha256sum -c "$work/$prefix.sha256" || return 1
  docker tag "$image" "$source_tag" || return 1
  test "$image" = "$(docker image inspect --format '{{.Id}}' "$source_tag")" || return 1
  # Explicit private local staging only; normal hosted CI keeps metadata only.
  if [ -n "${handoff:-}" ]; then
    python3 ci/archive_handoff.py "$archive" "$handoff" "$(cut -d ' ' -f1 "$work/$prefix.sha256")" "$(cat "$work/$prefix.bytes")" "$image" > "$out/$prefix-private-handoff.json" || return 1
  fi
  rm "$archive"
}
rehearse_archive "$expected" "$app_tag" runtime-image lifeline-ubuntu-runtime:qualification
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh "$app_tag" -ec 'test "$(id -u)" != 0; python -m pip check; python -c "import frappe,erpnext,lifeline_hospitality,cv2"; /work/bench-venv/bin/bench --version; node --version; yarn --version; restic version; mariadb --version; redis-server --version' > "$work/reimport-smoke.txt"
# Re-run the actual clean synthetic native installation/finance/recovery
# harness on the exact reimported app, not just package imports.
mkdir "$out/archive-reimport-native"
test "$expected" = "$(docker image inspect --format '{{.Id}}' "$app_tag")"
bash ci/qualify_combined_native.sh "$out/archive-reimport-native" "$expected"
bash ci/qualify_combined_native.sh "$out/archive-reimport-native" "$expected" scheduler-lifecycle
bash ci/qualify_combined_native.sh "$out/archive-reimport-native" "$expected" banking-reconciliation
rehearse_archive "$model" "$model_tag" tari-image lifeline-tari-runtime:qualification
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh "$model_tag" -ec 'test "$(id -u)" != 0; sha256sum /opt/llama-server /model.gguf' > "$work/model-reimport-payload.txt"
cmp "$out/native-tari/model-runtime/image-payload-sha256.txt" "$work/model-reimport-payload.txt"
mkdir -m 700 "$work/bridge"
modelcid=$(docker run -d --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec --memory 6g --cpus 2 --pids-limit 256 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$work/bridge:/bridge:rw" "$model_tag")
test "$(docker inspect --format '{{.Image}}' "$modelcid")" = "$model"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$modelcid")" = none
test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$modelcid")" = true
for _ in $(seq 1 180); do
  test "$(docker inspect --format '{{.State.Running}}' "$modelcid")" = true
  [ -S "$work/bridge/llama.sock" ] && break
  sleep 1
done
test -S "$work/bridge/llama.sock"
docker exec -i "$modelcid" python3.14 - <<'MODEL' > "$work/model-reimport-inference.json"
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
print(json.dumps({"classification":"SCOPED_REIMPORTED_MODEL_INFERENCE","startup":"PASS","startup_latency_ms":start,"labels":[r[0] for r in rows],"request_latency_ms":[r[1] for r in rows],"release_authorized":False}))
MODEL
docker rm -f "$modelcid" >/dev/null; modelcid=
# Exercise the restored pair through the genuine native gateway and browser.
bash ci/qualify_combined_tari.sh "$out/archive-reimport-native" "$expected" reimport
LIFELINE_RUNTIME_MODE=ubuntu-combined bash ci/native-browser-host.sh "$expected" "$out/archive-reimport-native/native-browser"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges -v "$PWD/ci/qualify_flow_runtime_layout.py:/probe/qualify_flow_runtime_layout.py:ro" -v "$PWD/ci/qualify_flow_daemon_lifecycle.py:/probe/lifecycle.py:ro" --entrypoint /work/qualified-venv/bin/python "$expected" /probe/lifecycle.py > "$out/archive-reimport-native/flow-lifecycle.json"
jq -n --arg image "$expected" '{classification:"EXACT_COMBINED_FLOW_LIFECYCLE",image_id:$image,exit:0,network:"none",agent_execution:"NOT_RUN",release_authorized:false}' > "$out/archive-reimport-native/flow-lifecycle-identity.json"
python3 - "$out" "$work" "$expected" "$GITHUB_SHA" "$model" <<'PY'
import json,pathlib,sys,hashlib
sys.path.insert(0,"ci")
from runtime_license_inventory import summarize
from collect_release_dossier import digest
out,work=map(pathlib.Path,sys.argv[1:3])
image,commit,model=sys.argv[3:]
review=json.loads((work/"combined-verification.json").read_text())
assert review["image_id"]==image and review["finance"]==review["browser"]=="PASS"
assert review["native_banking"]=="PASS_SCOPED_EXACT_APP_IMAGE"
assert review["same_host_restore"]=="PASS" and review["phase1_residual_risk"]["accepted"] is True
assert review["phase1_residual_risk"]["image_id"]==image and review["phase1_residual_risk"]["release_authorized"] is False
assert all(c["critical"]==0 and c["high"]==len(review["phase1_residual_risk"]["records"][name])<=2 for name,c in review["security"].items())
assert review["flow_daemon"]==review["flow_scheduler"]=="PASS_SCOPED_EXACT_APP_IMAGE"
from verify_combined_evidence import verify_archive_native,verify_archive_pair
from collect_release_dossier import read
reimport=out/"archive-reimport-native"
reimport_review=verify_archive_native(reimport,image)
pair_review=verify_archive_pair(reimport,image,model)
(out/"archive-reimport-pair-verification.json").write_text(json.dumps(pair_review,indent=2)+"\n")
(out/"archive-reimport-native-verification.json").write_text(json.dumps(reimport_review,indent=2)+"\n")
inference=read(work,"model-reimport-inference.json","SCOPED_REIMPORTED_MODEL_INFERENCE")
assert inference["startup"]=="PASS" and inference["labels"]==["A","D","N"]
def archive(name):
    value=(work/(name+".sha256")).read_text().split()[0]
    assert len(value)==64 and all(c in "0123456789abcdef" for c in value)
    size=int((work/(name+".bytes")).read_text())
    assert size>0
    return value,size
app_sha,app_bytes=archive("runtime-image")
model_sha,model_bytes=archive("tari-image")
for prefix,expected_id in (("runtime-image",image),("tari-image",model)):
    content=read(out,prefix+"-content-identity.json","SCOPED_DOCKER_SAVE_CONTENT_IDENTITY_NOT_RELEASE")
    assert content["image_id"]==expected_id and content["platform"]=="linux/amd64" and content["layer_digests"]=="PASS"
    assert type(content["layers"]) is int and content["layers"]>0
assert (work/"runtime-image.absent-before-load").read_text().strip()==image
assert (work/"tari-image.absent-before-load").read_text().strip()==model
(out/"tari-archive-reimport-payload.txt").write_bytes((work/"model-reimport-payload.txt").read_bytes())
(out/"tari-archive-reimport-inference.json").write_bytes((work/"model-reimport-inference.json").read_bytes())

licenses=summarize(json.loads((out/"runtime-image/syft.json").read_text()))
licenses["source_sbom_sha256"]=digest(out/"runtime-image/syft.json")
(out/"runtime-license-inventory.json").write_text(json.dumps(licenses,indent=2)+"\n")
(out/"paired-runtime-license-inventory.json").write_bytes((work/"paired-license-inventory.json").read_bytes())
(out/"combined-independent-verification.json").write_bytes((work/"combined-verification.json").read_bytes())
assert (out/"SHA256SUMS").read_bytes()==(work/"accepted-evidence-SHA256SUMS").read_bytes()
(out/"accepted-evidence-SHA256SUMS").write_bytes((work/"accepted-evidence-SHA256SUMS").read_bytes())
(out/"runtime-archive-reimport-smoke.txt").write_bytes((work/"reimport-smoke.txt").read_bytes())
report={"classification":"SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE","source_commit":commit,"image_id":image,"archive_sha256":app_sha,"archive_bytes":app_bytes,"model_image_id":model,"model_archive_sha256":model_sha,"model_archive_bytes":model_bytes,"model_payload_readback":"PASS","model_offline_inference":"PASS","fresh_synthetic_native_installation":"PASS","reimport_financial_requests":400,"reimport_database_restore":reimport_review["database_restore"],"reimport_attachment_restore":reimport_review["attachment_restore"],"reimport_financial_print":reimport_review["financial_print"],"reimport_banking":reimport_review["banking"],"reimport_scheduler_lifecycle":reimport_review["scheduler"],"reimport_browser":pair_review["browser"],"reimport_flow_daemon":pair_review["flow_daemon"],"reimport_flow_local_sessions":pair_review["flow_local_sessions"],"reimport_native_flow_site":pair_review["native_flow_site"],"reimport_tari_gateway":pair_review["tari_gateway"],"reimport_tari_speech":pair_review["tari_speech"],"upgrade_rollback":"NOT_RUN","accepted_evidence_manifest_sha256":digest(out/"accepted-evidence-SHA256SUMS"),"phase1_residual_risk":review["phase1_residual_risk"],"raw_application_severity":review["security"],"archive_integrity":"PASS","archive_config_and_layer_identity":"PASS","same_daemon_reimport":"PASS","original_image_registration_absent_before_load":True,"offline_nonroot_smoke":"PASS","full_image_binary_uploaded":False,"independent_host":"NOT_RUN","distribution_rights":"REVIEW_REQUIRED","production_key_custody":"NOT_RUN","release_authorized":False}
(out/"runtime-package-rehearsal.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
PY

# Retain the accepted receipt last, after all native reimport checks passed.
if [ -n "$handoff" ]; then
  python3 ci/archive_handoff.py complete "$handoff" "$out" > "$out/private-archive-handoff.json"
fi
