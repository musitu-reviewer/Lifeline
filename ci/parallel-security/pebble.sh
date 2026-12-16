#!/bin/bash
set -euo pipefail
export HOME=/work GOTOOLCHAIN=local GOMODCACHE=/work/modules GOCACHE=/work/go-cache CGO_ENABLED=0 GOFLAGS=-mod=readonly GOSUMDB=sum.golang.org
export PATH=/opt/go/bin:/usr/bin:/bin
cd /work
mkdir -p evidence
test "$(id -u)" != 0
# The exact combined-image Syft inventory was independently recovered in
# run 49893596643, job 153760818845, artifact 17042657973.
# Ubuntu's similarly named deb is Let's Encrypt Pebble, not this binary.
# Never derive the target source identity from that unrelated package.
module=github.com/canonical/pebble
version=v1.33.3-0.20261021134118-f036f355de35
revision=f036f355de3580c85ce04b30d4cf284e928b8afb
entry="$module/cmd/pebble"
case "$1" in
acquire)
  printf '%s\n' '{"source_image":"sha256:0ae8beb6d950511026f136034e12359c817fe1ae2018a334fb5ca08fee859db6","source_path":"/usr/bin/pebble","owner_review_run":49893596643,"owner_review_artifact":17042657973,"owner_review_artifact_digest":"sha256:ffb32079e8f4b1d6c914fa1c8eadc2042ccbf0e044c6d4b7308423c0da58ce78","module":"github.com/canonical/pebble","version":"v1.33.3-0.20261021134118-f036f355de35","revision":"f036f355de3580c85ce04b30d4cf284e928b8afb","baseline_compiler":"go1.27.3","dpkg_owner":null}' > evidence/baseline-identity.json
  # The checksum database and module proxy must authenticate the actual
  # recovered version; unavailable source is a failure, not a fallback.
  export GOPROXY=https://proxy.golang.org
  go mod download -json "$module@$version" > evidence/module-download.json
  python3.14 - "$module" "$version" "$revision" "$entry" <<'PY'
import json,pathlib,re,sys,shutil
name,version,revision,entry=sys.argv[1:]
info=json.loads(pathlib.Path("evidence/module-download.json").read_text())
assert info["Path"]==name and info["Version"]==version
assert version.endswith(revision[:12])
assert all(re.fullmatch(r"h1:[A-Za-z0-9+/]{43}=",info[k]) for k in ("Sum","GoModSum"))
origin=info.get("Origin") or {}
if origin.get("Hash"): assert origin["Hash"]==revision
shutil.copytree(info["Dir"],"/work/pebble-source")
pathlib.Path("evidence/input.json").write_text(json.dumps({"module":name,"version":version,"revision":revision,"entry":entry,"module_sum":info["Sum"],"go_mod_sum":info["GoModSum"],"release_authorized":False})+"\n")
PY
  cd pebble-source
  go mod download
  go mod verify
  test "$(go list -f '{{.ImportPath}} {{.Name}}' ./cmd/pebble)" = "$entry main"
  go list -deps ./cmd/pebble > /work/evidence/build-dependencies.txt
  sha256sum go.mod go.sum > /work/evidence/lock.sha256
  ;;
build)
  export GOPROXY=off
  cd pebble-source
  sha256sum -c /work/evidence/lock.sha256
  go mod verify
  # Versioned install preserves real module identity in Go build metadata.
  # No rewriting of module declarations or scanner metadata.
  for dest in /work/build-one /work/build-two; do
    mkdir -p "$dest"
    GOBIN="$dest" go install -trimpath "$entry@$version"
  done
  cmp /work/build-one/pebble /work/build-two/pebble
  go version -m /work/build-one/pebble | tee /work/evidence/candidate-go-build-info.txt
  python3.14 - "$module" "$version" "$entry" <<'PY'
import pathlib,sys
module,version,entry=sys.argv[1:]
lines=pathlib.Path("/work/evidence/candidate-go-build-info.txt").read_text().splitlines()
assert lines[0].split()[-1]=="go1.27.5"
rows=[line.split() for line in lines[1:]]
assert any(row[:2]==["path",entry] for row in rows)
assert any(row[:3]==["mod",module,version] for row in rows)
assert any(row[:2]==["build","CGO_ENABLED=0"] for row in rows)
PY
  sha256sum -c /work/evidence/lock.sha256
  /work/build-one/pebble help > /work/evidence/help.txt
  test -s /work/evidence/help.txt
  sha256sum /work/build-one/pebble > /work/evidence/binary.sha256
  printf '%s\n' '{"classification":"SCOPED_PEBBLE_GO_REBUILD","source_identity":"EXACT_RECOVERED_MODULE","patched_go":"1.27.5","offline_build":"PASS","repeat_binary_match":"PASS","cli_help":"PASS","native_service_compatibility":"NOT_RUN","full_runtime_scan":"NOT_RUN","release_authorized":false}' | tee /work/evidence/report.json
  ;;
*) exit 2;;
esac
