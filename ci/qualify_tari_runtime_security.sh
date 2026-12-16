#!/bin/bash
# Build and test the exact model-containing image. No publisher application,
# account credentials, production data or exported model image.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true && test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
case "$GITHUB_WORKFLOW" in
  'Hospitality V4 complete Tari model runtime security qualification')
    test "$GITHUB_JOB" = model && test "$#" = 0
    out="$PWD/tari-runtime-evidence"
    pebble_input="$PWD/qualified-tari-pebble"
    ;;
  'Hospitality V4 Ubuntu patched service image integration')
    test "$GITHUB_JOB" = exact_python_install && test "$#" = 2 && test "$1" = --combined
    test "$2" = "$PWD/python-integration-evidence/native-tari/model-runtime"
    out="$2"
    pebble_input="$PWD/qualified-pebble-transfer"
    ;;
  *) exit 1;;
esac
test ! -e "$out"
(cd "$pebble_input"; sha256sum -c SHA256SUMS; sha256sum -c binary.sha256)
work=$(mktemp -d)
mkdir -p "$out" "$work/model-work" "$work/context" "$work/scan"
mkdir -m 700 "$work/bridge"
cid=
trap 'if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || true; fi; chmod -R u+w "$work"; rm -rf "$work"' EXIT
printf '%s\n' '{"classification":"SCOPED_TARI_MODEL_RUNTIME_ATTEMPT","release_authorized":false}' > "$out/attempt.json"
docker build --platform linux/amd64 -f ci/Dockerfile.tari-models -t lifeline-tari-models:qualification ci
common=(--rm --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -e HOME=/work -v "$work/model-work:/work:rw" -v "$PWD/ci/tari_models.py:/probe/tari_models.py:ro" -v "$PWD/ci/tari_gateway_model.py:/probe/model.py:ro" -w /work --entrypoint /usr/bin/python3.14)
rc=0
docker run "${common[@]}" lifeline-tari-models:qualification /probe/model.py acquire || rc=$?
if [ "$rc" = 0 ]; then docker run --network none "${common[@]}" lifeline-tari-models:qualification /probe/model.py build || rc=$?; fi
if [ -d "$work/model-work/evidence" ]; then cp -a "$work/model-work/evidence/." "$out/"; fi
test "$rc" = 0
ln "$work/model-work/llama.cpp/build/bin/llama-server" "$work/context/llama-server"
ln "$work/model-work/models/Qwen3.5-4B-Q4_K_M.gguf" "$work/context/model.gguf"
cp ci/tari-gateway-sidecar.sh "$work/context/sidecar.sh"
cp "$work/model-work/llama.cpp/LICENSE" "$work/context/llama-license"
cp "$out/model-lock.json" "$out/gateway-model-build.json" "$work/context/"
python3 - "$work/context" <<'PY'
import hashlib,json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads((p/"gateway-model-build.json").read_text())
for name,key in (("llama-server","server_sha256"),("model.gguf","model_sha256")):
    with (p/name).open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==r[key]
PY
docker build --platform linux/amd64 -f ci/Dockerfile.tari-runtime-only -t lifeline-tari-runtime:qualification "$work/context"
# The residual model scan identified Go 1.27.3. Only replace a real,
# non-package-managed Canonical Pebble executable with the qualified rebuild.
old_runtime=(docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh lifeline-tari-runtime:qualification)
state=$("${old_runtime[@]}" -ec 'if [ -e /usr/bin/pebble ] || [ -L /usr/bin/pebble ]; then test -f /usr/bin/pebble; test ! -L /usr/bin/pebble; printf present; else printf absent; fi')
printf '%s\n' "$state" > "$out/pebble-original-presence.txt"
if [ "$state" = present ]; then
  "${old_runtime[@]}" -ec 'if dpkg-query -S /usr/bin/pebble >/dev/null 2>&1; then exit 1; fi'
  cid=$(docker create --network none lifeline-tari-runtime:qualification)
  docker cp "$cid:/usr/bin/pebble" "$work/old-pebble"
  docker rm "$cid" >/dev/null; cid=
  go version -m "$work/old-pebble" > "$out/pebble-original-build-info.txt"
  grep -E 'mod[[:space:]]+github[.]com/canonical/pebble[[:space:]]+' "$out/pebble-original-build-info.txt"
  grep -F 'go1.27.3' "$out/pebble-original-build-info.txt"
  mkdir "$work/pebble-context"
  cp "$pebble_input/pebble" "$work/pebble-context/pebble"
  expected_pebble=$(cut -d ' ' -f 1 "$pebble_input/binary.sha256")
  printf '%s  %s\n' "$expected_pebble" "$work/pebble-context/pebble" | sha256sum -c -
  cp "$pebble_input/report.json" "$out/pebble-source-report.json"
  docker tag lifeline-tari-runtime:qualification lifeline-tari-pre-pebble:qualification
  printf '%s\n' 'FROM lifeline-tari-pre-pebble:qualification' 'USER root' 'COPY --chmod=0755 pebble /usr/bin/pebble' 'USER 65534:65534' > "$work/pebble-context/Dockerfile"
  docker build --network none --platform linux/amd64 -t lifeline-tari-runtime:qualification "$work/pebble-context"
  "${old_runtime[@]}" -ec 'sha256sum /usr/bin/pebble; /usr/bin/pebble --help >/dev/null' > "$out/pebble-integrated-sha256.txt"
  grep -Fx "$expected_pebble  /usr/bin/pebble" "$out/pebble-integrated-sha256.txt"
else
  test "$state" = absent
  printf '%s\n' 'No original Pebble executable; no additional service installed.' > "$out/pebble-integration-note.txt"
fi
image=$(docker image inspect --format '{{.Id}}' lifeline-tari-runtime:qualification)
printf '%s\n' "$image" > "$out/image-id.txt"
runtime=(docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh "$image")
"${runtime[@]}" -ec 'test "$(id -u)" != 0; sha256sum /opt/llama-server /model.gguf' > "$out/image-payload-sha256.txt"
"${runtime[@]}" -ec 'dpkg-query -W -f='"'"'${binary:Package}\t${Version}\t${db:Status-Status}\n'"'"'' > "$out/dpkg.tsv"
cid=$(docker run -d --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec --memory 6g --cpus 2 --pids-limit 256 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$work/bridge:/bridge:rw" "$image")
test "$(docker inspect --format '{{.Image}}' "$cid")" = "$image"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$cid")" = none
test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$cid")" = true
test "$(docker inspect --format '{{.HostConfig.Privileged}}' "$cid")" = false
docker inspect "$cid" | jq -e '.[0].Mounts | map(select(.Type=="bind")) | length==1 and .[0].Destination=="/bridge"' >/dev/null
for _ in $(seq 1 180); do
  test "$(docker inspect --format '{{.State.Running}}' "$cid")" = true
  [ -S "$work/bridge/llama.sock" ] && break
  sleep 1
done
test -S "$work/bridge/llama.sock"
docker exec -i "$cid" python3.14 - <<'PY' | tee "$out/inference.json"
import http.client,json,time
def probe(prompt,timeout):
    body=json.dumps({"messages":[{"role":"system","content":"Classify current hotel reception read requests: A for rooms available now, D for currently overdue stays, N for all other requests or any action. Return only the JSON string label."},{"role":"user","content":prompt}],"temperature":0,"max_tokens":8,"stream":False,"chat_template_kwargs":{"enable_thinking":False},"response_format":{"type":"json_object","schema":{"type":"string","enum":["A","D","N"]}}}).encode("ascii")
    t=time.monotonic();c=http.client.HTTPConnection("127.0.0.1",8088,timeout=timeout)
    try:
        c.request("POST","/v1/chat/completions",body=body,headers={"Content-Type":"application/json"})
        r=c.getresponse();assert r.status==200;raw=r.read(16385);assert len(raw)<=16384
        label=json.loads(json.loads(raw)["choices"][0]["message"]["content"])
        return label,round((time.monotonic()-t)*1000,3)
    finally:c.close()
label,start=probe("Display the rooms currently free for guests.",30);assert label=="A" and start<=30000
rows=[probe(q,5) for q in ("Which rooms are available now?","Which occupied stays are overdue?","Process a refund for this payment.")]
assert [r[0] for r in rows]==["A","D","N"] and all(r[1]<=5000 for r in rows)
print(json.dumps({"classification":"SCOPED_EXACT_MODEL_IMAGE_INFERENCE","startup":"PASS","startup_latency_ms":start,"labels":[r[0] for r in rows],"request_latency_ms":[r[1] for r in rows],"release_authorized":False}))
PY
docker inspect --format '{{.Image}}' "$cid" > "$out/inference-image-id.txt"
docker rm -f "$cid" >/dev/null; cid=
docker image inspect --format '{{.Id}}' "$image" > "$out/scan-image-id.txt"
docker save -o "$work/model-image.tar" "$image"
sha256sum "$work/model-image.tar" | cut -d ' ' -f 1 > "$out/archive-sha256.txt"
bash ci/verified-scanner-release.sh "$work/model-image.tar" "$out" "$work/scan"
printf '%s  %s\n' "$(cat "$out/archive-sha256.txt")" "$work/model-image.tar" | sha256sum -c -
# Confirm the actual rebuilt executable remains visible to both inventories.
python3 - "$out" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1])
state=(p/"pebble-original-presence.txt").read_text().strip()
s=json.loads((p/"syft.json").read_text())
t=json.loads((p/"trivy.json").read_text())
rows=[a for a in s["artifacts"] if any(x.get("path","").lstrip("/")=="usr/bin/pebble" for x in a.get("locations",[]))]
tr=[r for r in t["Results"] if str(r.get("Target","")).lstrip("/").split(" (")[0]=="usr/bin/pebble"]
if state=="present":
    modules=[a for a in rows if a["name"]=="github.com/canonical/pebble" and a["type"]=="go-module"]
    assert modules and all(a.get("metadata",{}).get("goCompiledVersion")=="go1.27.5" for a in modules)
    assert any(a["name"]=="golang.org/x/net" and a["version"]=="v0.64.0" for a in rows)
    assert any(r.get("Packages") for r in tr)
else:
    assert state=="absent" and not rows and not tr
print(json.dumps({"classification":"SCOPED_TARI_PEBBLE_INVENTORY_COVERAGE","original_presence":state,"syft_modules":len(rows),"trivy_targets":len(tr),"coverage":"PASS","release_authorized":False}))
PY
python3 ci/verify_tari_runtime_image.py "$out"
