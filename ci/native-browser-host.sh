#!/bin/bash
# Stock runner browser, isolated digest-pinned native fixture. No privileged
# container, host networking, sandbox bypass, or TLS verification bypass.
set -euo pipefail
umask 077
python3 ci/github_browser_context.py
test "$(id -u)" != 0
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
repo="$PWD"
runtime_mode="${LIFELINE_RUNTIME_MODE:-publisher}"
image=docker.io/frappe/erpnext@sha256:de6a89a1f2ea3fd5268ecdccda8ce8d42880abba1545238726dbc055f9c3df41
out="$repo/native-evidence"
if [ "$runtime_mode" = ubuntu-combined ]; then
  test "$#" = 2
  image="$1"
  test "$image" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
  [[ "$image" =~ ^sha256:[a-f0-9]{64}$ ]]
  out=$(realpath "$2")
  case "$out" in
    "$repo/python-integration-evidence/native-browser") ;;
    "$repo/python-integration-evidence/archive-reimport-native/native-browser")
      test "$image" = "$(docker image inspect --format '{{.Id}}' lifeline-archive-rehearsal:qualification)";;
    *) exit 1;;
  esac
else
  test "$runtime_mode" = publisher && test "$#" = 0
fi
mkdir -p "$out"
work=$(mktemp -d /tmp/lifeline-host-browser.XXXXXXXX)
name="lifeline-browser-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
network="$name-net"
cleanup() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT
# Package installation uses the runner's standard signed package sources.
sudo apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false update
sudo apt-get -y --no-remove --no-install-recommends install python3-selenium libnss3-tools
command -v google-chrome
docker network create "$network" >/dev/null
docker run -d --name "$name" --network "$network" --publish 127.0.0.1:18080:18080 --user 0 --security-opt no-new-privileges --entrypoint /bin/sleep "$image" infinity >/dev/null
if [ "$runtime_mode" = ubuntu-combined ]; then
  test "$(docker inspect --format '{{.Image}}' "$name")" = "$image"
  printf '%s\n' "$image" > "$out/browser-image-id.txt"
fi
test "$(docker port "$name" 18080/tcp)" = "127.0.0.1:18080"
docker exec "$name" mkdir -m 0755 /qualification
# Only public tracked source is unpacked here; the private handoff remains in /tmp.
git archive HEAD | docker exec -i "$name" tar -x -C /qualification
docker exec "$name" chmod 0755 /qualification
context=()
for key in CI GITHUB_ACTIONS GITHUB_REPOSITORY GITHUB_REPOSITORY_ID GITHUB_REF RUNNER_ENVIRONMENT GITHUB_JOB GITHUB_WORKFLOW GITHUB_EVENT_NAME GITHUB_SHA GITHUB_RUN_ID GITHUB_RUN_ATTEMPT; do
  context+=(-e "$key=${!key}")
done
docker exec "${context[@]}" -e LIFELINE_BROWSER_MODE=host -e "LIFELINE_RUNTIME_MODE=$runtime_mode" -w /qualification "$name" bash ci/native-browser-smoke.sh > "$work/server-output.log" 2>&1 & fixture_pid=$!
ready=0
for _ in $(seq 1 900); do
  if docker exec "$name" test -f /tmp/lifeline-browser-handoff/ready; then ready=1; break; fi
  if ! kill -0 "$fixture_pid" 2>/dev/null; then break; fi
  sleep 1
done
if [ "$ready" != 1 ]; then
  echo "Native fixture did not reach authenticated TLS handoff"
  # Report only stage/exception types from the isolated synthetic log.
  # Never publish the raw log, request data or ephemeral credentials.
  python3 - "$work/server-output.log" "$out/fixture-failure.json" <<'PY'
import json,pathlib,re,sys
text=pathlib.Path(sys.argv[1]).read_text(errors="replace")
stages=[]
for line in text.splitlines():
    if re.search(r"(?i)(password|secret|token|authorization|cookie|credential|site_config)",line):continue
    m=re.search(r"Native fixture failed at script line ([0-9]+) \(exit ([0-9]+)\)",line)
    if m:stages.append({"script_line":int(m[1]),"exit":int(m[2])})
classes=sorted(set(re.findall(r"(?m)^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception)):",text)))
report={"classification":"SYNTHETIC_BROWSER_FIXTURE_FAILURE","stages":stages[-10:],"exception_types":classes[:20],"release_authorized":False}
pathlib.Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
PY
  docker cp "$name:/qualification/native-evidence/." "$out/" 2>/dev/null || true
  exit 1
fi
# Only two explicitly named synthetic handoff files leave the container.
for file in credential.json ca.pem; do
  docker exec "$name" cat "/tmp/lifeline-browser-handoff/$file" > "$work/$file"
  chmod 600 "$work/$file"
done
docker exec "$name" rm -f /tmp/lifeline-browser-handoff/credential.json
mkdir -p "$work/home/.pki/nssdb"
HOME="$work/home" certutil -N -d "sql:$work/home/.pki/nssdb" --empty-password
HOME="$work/home" certutil -A -d "sql:$work/home/.pki/nssdb" -n lifeline-disposable-ci-ca -t 'C,,' -i "$work/ca.pem"
curl --noproxy '*' --fail --silent --show-error --cacert "$work/ca.pem" --resolve lifeline-v4.test:18080:127.0.0.1 https://lifeline-v4.test:18080/login -o /dev/null
# Match direct built banking entry resources to their actual HTTPS response bytes.
docker cp "$name:/qualification/native-evidence/banking-entry-assets.json" "$work/banking-entry-assets.json"
python3 - "$work" "$out/banking-entry-https.json" <<'PY'
import hashlib,json,pathlib,re,subprocess,sys
sys.path.insert(0,'ci')
from banking_asset_preflight import _ASSET
work,out=map(pathlib.Path,sys.argv[1:])
report=json.loads((work/'banking-entry-assets.json').read_text())
assert report['classification']=='SCOPED_BANKING_ENTRY_ASSET_BYTES_NOT_RELEASE' and report['release_authorized'] is False
assets=report['assets']
assert 0<len(assets)<=256
results=[]
for row in assets:
    path=row['path']
    assert isinstance(path,str) and len(path)<=256 and _ASSET.fullmatch(path)
    assert type(row['bytes']) is int and 0<row['bytes']<=64*1024*1024
    target=work/'banking-entry-download'
    target.unlink(missing_ok=True)
    p=subprocess.run(['curl','--noproxy','*','--silent','--show-error','--fail','--cacert',str(work/'ca.pem'),'--resolve','lifeline-v4.test:18080:127.0.0.1','--max-time','20','--max-filesize',str(row['bytes']),'-o',str(target),'-w','%{http_code}\n%{content_type}','https://lifeline-v4.test:18080'+path],capture_output=True,text=True,timeout=25)
    actual=hashlib.sha256(target.read_bytes()).hexdigest() if p.returncode==0 and target.is_file() else None
    status,_,raw_mime=p.stdout.partition('\n')
    mime=raw_mime.split(';',1)[0].strip().lower()
    mime=mime if len(mime)<=96 and re.fullmatch(r'[a-z0-9.+-]+/[a-z0-9.+-]+',mime) else ''
    suffix=path.rsplit('.',1)[-1]
    expected={'js':{'text/javascript','application/javascript','text/ecmascript','application/ecmascript','application/x-javascript','text/x-javascript'},'css':{'text/css'}}
    expected['mjs']=expected['js']
    mime_identity=mime in expected.get(suffix,set())
    results.append({'path':path,'status':int(status) if status.isdigit() else 0,'exit':p.returncode,'byte_identity':actual==row['sha256'] and target.is_file() and target.stat().st_size==row['bytes'],'content_type':mime,'mime_identity':mime_identity})
    target.unlink(missing_ok=True)
ok=all(r['status']==200 and r['exit']==0 and r['byte_identity'] and r['mime_identity'] for r in results)
out.write_text(json.dumps({'classification':'SCOPED_BANKING_ENTRY_HTTPS_READBACK_NOT_RELEASE','results':results,'direct_entry_assets':'PASS' if ok else 'FAIL','emitted_code_assets':('PASS' if ok else 'FAIL') if report.get('emitted_code_inventory') is True else 'NOT_VERIFIED','dynamic_imports':'NOT_VERIFIED','release_authorized':False},indent=2)+'\n')
print(json.dumps({'classification':'SCOPED_BANKING_ENTRY_HTTPS_READBACK_NOT_RELEASE','assets':len(results),'passed':sum(r['status']==200 and r['exit']==0 and r['byte_identity'] and r['mime_identity'] for r in results),'release_authorized':False}))
if not ok: raise SystemExit('Banking direct entry HTTPS byte or MIME identity failed')
PY

# The stock runner uses its installed Chrome and matching driver, non-root.
# Keep only structured browser evidence; never persist raw driver or server logs.
set +e
HOME="$work/home" NO_PROXY="localhost,127.0.0.1,lifeline-v4.test" no_proxy="localhost,127.0.0.1,lifeline-v4.test" /usr/bin/python3 ci/native_browser_acceptance.py browser-host --work "$work" > "$work/browser-output.log" 2>&1
browser_rc=$?
set -e
python3 - "$work/browser-output.log" "$out/browser-result.json" <<'PY'
import json,pathlib,sys
allowed={"SYNTHETIC_BROWSER_STAGE_FAILURE","NATIVE_BROWSER_STARTUP_FAILURE","PREAUTH_BROWSER_DIAGNOSTICS","NATIVE_BROWSER_SERVER_IDENTITY","NATIVE_PAGE_BROWSER_PREFLIGHT","SYNTHETIC_DESK_DIAGNOSTICS","SYNTHETIC_SCREENSHOT_CAPTURE_FAILURE","ACTUAL_SANDBOXED_CHROMIUM_NATIVE_RECEPTION"}
rows=[]
for line in pathlib.Path(sys.argv[1]).read_text(errors="replace").splitlines():
    try: row=json.loads(line)
    except ValueError: continue
    if isinstance(row,dict) and row.get("classification") in allowed: rows.append(row)
pathlib.Path(sys.argv[2]).write_text(json.dumps(rows,indent=2)+"\n")
# Print classification only; detailed structured reports are retained.
for row in rows: print(row["classification"])
PY
if [ "$browser_rc" != 0 ]; then
  docker cp "$name:/qualification/native-evidence/." "$out/" 2>/dev/null || true
  exit "$browser_rc"
fi
docker exec "$name" touch /tmp/lifeline-browser-handoff/accepted
wait "$fixture_pid"
docker cp "$name:/qualification/native-evidence/." "$out/"
test -s "$out/browser-readback.json"
# Only export the eight explicitly admitted PNGs after native DB readback.
# Do not export the browser profile, credentials, CA, or raw logs.
python3 - "$work/approved-screenshots" "$out/screenshots" <<'PY'
import hashlib,json,pathlib,shutil,sys
from ci.native_browser_acceptance import SCREENSHOT_LABELS
src,dst=map(pathlib.Path,sys.argv[1:])
manifest=src/"screenshots.json"
assert src.is_dir() and not src.is_symlink() and manifest.is_file() and not manifest.is_symlink()
report=json.loads(manifest.read_text())
assert report["classification"]=="ACTUAL_SYNTHETIC_RECEPTION_VIEWPORT_EVIDENCE" and report["release_authorized"] is False
names=[label+".png" for label in SCREENSHOT_LABELS]
assert [r["file"] for r in report["screenshots"]]==names
assert {p.name for p in src.iterdir()}==set(names+["screenshots.json"])
for row in report["screenshots"]:
    p=src/row["file"]
    assert p.is_file() and not p.is_symlink()
    data=p.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n") and len(data)==row["bytes"] and hashlib.sha256(data).hexdigest()==row["sha256"]
dst.mkdir()
for name in names+["screenshots.json"]:shutil.copyfile(src/name,dst/name)
print("Eight synthetic viewport captures independently hash-verified")
PY
