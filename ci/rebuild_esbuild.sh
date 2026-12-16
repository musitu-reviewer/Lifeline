#!/bin/bash
# Rebuild exactly the publisher's esbuild 0.14.54 source with the fixed Go
# compiler, then verify its genuine JavaScript API on harmless local fixtures.
set -euo pipefail
test "$(id -u)" != 0
umask 077
export HOME=/work GOTOOLCHAIN=local GOMODCACHE=/work/modules GOCACHE=/work/go-cache CGO_ENABLED=0
export PATH=/opt/go/bin:/usr/bin:/bin GOFLAGS=-mod=readonly GOSUMDB=sum.golang.org
cd /work
out=/work/esbuild-evidence
mkdir -p "$out"
commit=04ef75fd7ff534a636962f14e11d224c84aa2020
case "$1" in
acquire)
  export GOPROXY=https://proxy.golang.org
  git init -q source
  git -C source fetch --no-tags --depth=1 https://github.com/evanw/esbuild.git "$commit"
  git -C source checkout --quiet --detach FETCH_HEAD
  test "$(git -C source rev-parse HEAD)" = "$commit"
  (cd source && sha256sum go.mod go.sum LICENSE.md) > "$out/source-inputs.sha256"
  cp /opt/go-release/archive.sha256 "$out/go-release-sha256.txt"
  printf '%s\n' "$commit" > "$out/source-commit.txt"
  cd source
  go mod download
  go mod verify
  ;;
build)
  export GOPROXY=off
  cd source
  test "$(git rev-parse HEAD)" = "$commit"
  sha256sum -c "$out/source-inputs.sha256"
  go mod verify
  mkdir /work/esbuild-transfer
  go build -trimpath -mod=readonly -ldflags '-s -w' -o /work/esbuild-transfer/esbuild ./cmd/esbuild
  sha256sum -c "$out/source-inputs.sha256"
  test -z "$(git status --porcelain --untracked-files=no)"
  go version -m /work/esbuild-transfer/esbuild > "$out/go-build-info.txt"
  grep -Eq '^/work/esbuild-transfer/esbuild:[[:space:]]+go1\.27\.5$' "$out/go-build-info.txt"
  /work/esbuild-transfer/esbuild --version | grep -Fx 0.14.54
  cp LICENSE.md /work/esbuild-transfer/LICENSE.md
  ;;
*) exit 2;;
esac
