#!/bin/bash
# Public source only, no real repository, data or external backend credentials.
set -euo pipefail
test "$(id -u)" != 0
umask 077
export HOME=/work GOTOOLCHAIN=local GOMODCACHE=/work/modules GOCACHE=/work/go-cache CGO_ENABLED=0
export PATH=/opt/go/bin:/usr/bin:/bin GOFLAGS=-mod=readonly GOSUMDB=sum.golang.org
cd /work
out=/work/restic-evidence
mkdir -p "$out"
case "$1" in
acquire)
  export GOPROXY=https://proxy.golang.org
  git init -q restic-src
  git -C restic-src fetch --no-tags --depth=1 https://github.com/restic/restic.git 9c88ff768f10c192dc6a87619a65a16374080e33
  git -C restic-src checkout --quiet --detach FETCH_HEAD
  test "$(git -C restic-src rev-parse HEAD)" = 9c88ff768f10c192dc6a87619a65a16374080e33
  test -f restic-src/LICENSE
  cp /opt/go-release/archive.sha256 "$out/go-release-sha256.txt"
  git -C restic-src rev-parse HEAD > "$out/source-commit.txt"
  (cd restic-src && sha256sum go.mod go.sum LICENSE) > "$out/source-inputs.sha256"
  cd restic-src
  go mod download
  go mod verify
  ;;
build)
  export GOPROXY=off
  cd restic-src
  test "$(git rev-parse HEAD)" = 9c88ff768f10c192dc6a87619a65a16374080e33
  sha256sum -c "$out/source-inputs.sha256"
  go mod verify
  mkdir /work/restic-built
  go build -trimpath -mod=readonly -ldflags '-s -w -X main.version=0.20.0' -o /work/restic-built/restic ./cmd/restic
  sha256sum -c "$out/source-inputs.sha256"
  test -z "$(git status --porcelain --untracked-files=no)"
  go version -m /work/restic-built/restic > "$out/go-build-info.txt"
  grep -Eq '^/work/restic-built/restic:[[:space:]]+go1\.27\.5$' "$out/go-build-info.txt"
  sha256sum /work/restic-built/restic | sed 's|/work/restic-built/||' > "$out/restic-binary.sha256"
  /work/restic-built/restic version | tee "$out/candidate-version.txt"
  /usr/bin/restic version > "$out/previous-version.txt"
  # Verify read/write interoperability with a repository created using the
  # previous Ubuntu package, retaining the prior repository format.
  work=$(mktemp -d /work/restic-test.XXXXXXXX)
  trap 'rm -rf "$work"' EXIT
  mkdir "$work/input"
  printf 'LIFELINE SYNTHETIC BACKUP\n' > "$work/input/folio.txt"
  python3.14 -c 'import secrets;print(secrets.token_urlsafe(32))' > "$work/password"
  export RESTIC_PASSWORD_FILE="$work/password"
  old=/usr/bin/restic; new=/work/restic-built/restic
  "$old" -r "$work/repository" init > "$out/old-init.log"
  "$old" -r "$work/repository" backup "$work/input" > "$out/old-backup.log"
  "$new" -r "$work/repository" check --read-data > "$out/new-check-old.log"
  "$new" -r "$work/repository" restore latest --target "$work/restored-new" > "$out/new-restore-old.log"
  cmp "$work/input/folio.txt" "$work/restored-new$work/input/folio.txt"
  printf 'second synthetic version\n' >> "$work/input/folio.txt"
  "$new" -r "$work/repository" backup "$work/input" > "$out/new-backup.log"
  "$old" -r "$work/repository" check --read-data > "$out/old-check-new.log"
  "$old" -r "$work/repository" restore latest --target "$work/restored-old" > "$out/old-restore-new.log"
  cmp "$work/input/folio.txt" "$work/restored-old$work/input/folio.txt"
  printf '%s\n' '{"classification":"SCOPED_RESTIC_PATCHED_GO_REBUILD","go":"1.27.5","restic":"0.20.0","previous_repository_restore":"PASS","new_backup_previous_reader":"PASS","full_candidate_scan":"NOT_RUN","release_authorized":false}' | tee "$out/report.json"
  ;;
*) exit 2;;
esac
