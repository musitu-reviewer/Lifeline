#!/bin/bash
set -euo pipefail
export HOME=/work GOTOOLCHAIN=local GOMODCACHE=/work/modules GOCACHE=/work/go-cache CGO_ENABLED=0 GOFLAGS=-mod=readonly GOSUMDB=sum.golang.org
export PATH=/opt/go/bin:/usr/bin:/bin
cd /work
mkdir -p evidence
test "$(id -u)" != 0
case "$1" in
acquire)
  test -x /usr/bin/pebble
  dpkg-query -S /usr/bin/pebble | tee evidence/owner.txt
  go version -m /usr/bin/pebble | tee evidence/baseline-go-build-info.txt
  python3.14 - <<'PY'
import json,pathlib,re,subprocess
text=pathlib.Path("evidence/baseline-go-build-info.txt").read_text()
lines=[x.strip().split() for x in text.splitlines()]
mod=[x for x in lines if x and x[0]=="mod"]
path=[x for x in lines if x and x[0]=="path"]
assert len(mod)==len(path)==1
name,version=mod[0][1:3]; entry=path[0][1]
assert name=="github.com/canonical/pebble" and entry.startswith(name+"/") and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?",version)
p=subprocess.run(["go","mod","download","-json",name+"@"+version],capture_output=True,text=True,check=True)
info=json.loads(p.stdout);assert info["Path"]==name and info["Version"]==version and info["Sum"].startswith("h1:")
import shutil
shutil.copytree(info["Dir"],"/work/pebble-source")
pathlib.Path("evidence/input.json").write_text(json.dumps({"module":name,"version":version,"entry":entry,"module_sum":info["Sum"],"go_mod_sum":info["GoModSum"],"release_authorized":False}))
PY
  cd pebble-source
  go mod download
  go mod verify
  sha256sum go.mod go.sum > /work/evidence/lock.sha256
  ;;
build)
  export GOPROXY=off
  cd pebble-source
  sha256sum -c /work/evidence/lock.sha256
  go mod verify
  entry=$(python3.14 -c 'import json;print(json.load(open("/work/evidence/input.json"))["entry"])')
  go build -trimpath -mod=readonly -o /work/pebble-qualified "$entry"
  go version -m /work/pebble-qualified | tee /work/evidence/candidate-go-build-info.txt
  grep -Eq '^/work/pebble-qualified:[[:space:]]+go1\.27\.5$' /work/evidence/candidate-go-build-info.txt
  sha256sum -c /work/evidence/lock.sha256
  /usr/bin/pebble version > /work/evidence/old-version.txt
  /work/pebble-qualified version > /work/evidence/new-version.txt
  /work/pebble-qualified help > /work/evidence/help.txt
  sha256sum /work/pebble-qualified > /work/evidence/binary.sha256
  printf '%s\n' '{"classification":"SCOPED_PEBBLE_GO_REBUILD","patched_go":"1.27.5","offline_build":"PASS","full_runtime_scan":"NOT_RUN","release_authorized":false}' | tee /work/evidence/report.json
  ;;
*) exit 2;;
esac
