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
  go list -m all > "$out/original-module-graph.txt"
  cp go.mod "$out/original-go.mod"; cp go.sum "$out/original-go.sum"
  # Deliberate dependency upgrade, not a renamed or suppressed scanner match.
  GOFLAGS= go get golang.org/x/net@v0.64.0
  go mod download
  go mod verify
  test "$(go list -m -f '{{.Version}}' golang.org/x/net)" = v0.64.0
  go list -m all > "$out/updated-module-graph.txt"
  git diff -- go.mod go.sum > "$out/module-lock.patch"
  test -s "$out/module-lock.patch"
  test "$(git diff --name-only | sort | tr '\n' ' ')" = "go.mod go.sum "
  sha256sum go.mod go.sum LICENSE > "$out/updated-source-inputs.sha256"
  ;;
build)
  export GOPROXY=off
  cd restic-src
  test "$(git rev-parse HEAD)" = 9c88ff768f10c192dc6a87619a65a16374080e33
  sha256sum -c "$out/updated-source-inputs.sha256"
  go mod verify
  mkdir /work/restic-built
  go build -trimpath -mod=readonly -ldflags '-s -w -X main.version=0.20.0' -o /work/restic-built/restic ./cmd/restic
  sha256sum -c "$out/updated-source-inputs.sha256"
  test "$(git diff --name-only | sort | tr '\n' ' ')" = "go.mod go.sum "
  git diff -- go.mod go.sum > /work/observed-module-lock.patch
  cmp /work/observed-module-lock.patch "$out/module-lock.patch"
  go version -m /work/restic-built/restic > "$out/go-build-info.txt"
  grep -Eq '^/work/restic-built/restic:[[:space:]]+go1\.27\.5$' "$out/go-build-info.txt"
  grep -Eq '^[[:space:]]*dep[[:space:]]+golang.org/x/net[[:space:]]+v0\.64\.0[[:space:]]' "$out/go-build-info.txt"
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
  # Produce a genuine replacement Debian package from the tested binary.
  # The original Ubuntu binary is not copied or masked in the candidate.
  pkg=/work/restic-package
  mkdir -p "$pkg"/{DEBIAN,usr/bin,usr/share/doc/restic,usr/share/man/man1,usr/share/bash-completion/completions,usr/share/fish/vendor_completions.d,usr/share/zsh/vendor-completions}
  install -m 755 "$new" "$pkg/usr/bin/restic"
  install -m 644 /work/restic-src/LICENSE "$pkg/usr/share/doc/restic/copyright"
  install -m 644 /work/restic-src/README.md "$pkg/usr/share/doc/restic/README.md"
  "$new" generate --man "$pkg/usr/share/man/man1" --bash-completion "$pkg/usr/share/bash-completion/completions/restic" --fish-completion "$pkg/usr/share/fish/vendor_completions.d/restic.fish" --zsh-completion "$pkg/usr/share/zsh/vendor-completions/_restic"
  find "$pkg/usr/share/man/man1" -type f -name '*.1' -exec gzip -n -9 {} +
  cat > "$pkg/DEBIAN/control" <<'CONTROL'
Package: restic
Version: 0.20.0+lifeline2
Architecture: amd64
Maintainer: MUSITU Engineering
Section: utils
Priority: optional
Description: Restic upstream 0.20.0, independently rebuilt for qualification
 Rebuilt from the pinned upstream release using Go 1.27.5 and x/net v0.64.0.
 Not an official Ubuntu or upstream Restic binary package.
CONTROL
  # The synthetic backup uses umask 077. Package system directory modes
  # explicitly so installation never changes /usr or /usr/bin permissions.
  find "$pkg" -type d -exec chmod 755 {} +
  find "$pkg" -type f -exec chmod 644 {} +
  chmod 755 "$pkg/usr/bin/restic"
  (cd "$pkg" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
  chmod 644 "$pkg/DEBIAN/md5sums"
  mkdir /work/restic-transfer
  dpkg-deb --root-owner-group --build "$pkg" /work/restic-transfer/restic_0.20.0+lifeline2_amd64.deb
  dpkg-deb -f /work/restic-transfer/restic_0.20.0+lifeline2_amd64.deb Package Version Architecture > "$out/replacement-package-identity.txt"
  (cd /work/restic-transfer && sha256sum *.deb > SHA256SUMS)
  cp "$out/restic-binary.sha256" /work/restic-transfer/
  cp "$out/source-commit.txt" /work/restic-transfer/
  cp "$out/go-release-sha256.txt" /work/restic-transfer/
  printf '%s\n' '{"classification":"SCOPED_RESTIC_PATCHED_GO_XNET_REBUILD","go":"1.27.5","x_net":"v0.64.0","restic":"0.20.0","previous_repository_restore":"PASS","new_backup_previous_reader":"PASS","full_candidate_scan":"NOT_RUN","release_authorized":false}' | tee "$out/report.json"
  ;;
*) exit 2;;
esac
 "$out/go-build-info.txt"
  grep -Eq '^[[:space:]]*dep[[:space:]]+golang.org/x/net[[:space:]]+v0\.64\.0[[:space:]]' "$out/go-build-info.txt"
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
  # Produce a genuine replacement Debian package from the tested binary.
  # The original Ubuntu binary is not copied or masked in the candidate.
  pkg=/work/restic-package
  mkdir -p "$pkg"/{DEBIAN,usr/bin,usr/share/doc/restic,usr/share/man/man1,usr/share/bash-completion/completions,usr/share/fish/vendor_completions.d,usr/share/zsh/vendor-completions}
  install -m 755 "$new" "$pkg/usr/bin/restic"
  install -m 644 /work/restic-src/LICENSE "$pkg/usr/share/doc/restic/copyright"
  install -m 644 /work/restic-src/README.md "$pkg/usr/share/doc/restic/README.md"
  "$new" generate --man "$pkg/usr/share/man/man1" --bash-completion "$pkg/usr/share/bash-completion/completions/restic" --fish-completion "$pkg/usr/share/fish/vendor_completions.d/restic.fish" --zsh-completion "$pkg/usr/share/zsh/vendor-completions/_restic"
  find "$pkg/usr/share/man/man1" -type f -name '*.1' -exec gzip -n -9 {} +
  cat > "$pkg/DEBIAN/control" <<'CONTROL'
Package: restic
Version: 0.20.0+lifeline2
Architecture: amd64
Maintainer: MUSITU Engineering
Section: utils
Priority: optional
Description: Restic upstream 0.20.0, independently rebuilt for qualification
 Rebuilt from the pinned upstream release using Go 1.27.5.
 Not an official Ubuntu or upstream Restic binary package.
CONTROL
  # The synthetic backup uses umask 077. Package system directory modes
  # explicitly so installation never changes /usr or /usr/bin permissions.
  find "$pkg" -type d -exec chmod 755 {} +
  find "$pkg" -type f -exec chmod 644 {} +
  chmod 755 "$pkg/usr/bin/restic"
  (cd "$pkg" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
  chmod 644 "$pkg/DEBIAN/md5sums"
  mkdir /work/restic-transfer
  dpkg-deb --root-owner-group --build "$pkg" /work/restic-transfer/restic_0.20.0+lifeline2_amd64.deb
  dpkg-deb -f /work/restic-transfer/restic_0.20.0+lifeline2_amd64.deb Package Version Architecture > "$out/replacement-package-identity.txt"
  (cd /work/restic-transfer && sha256sum *.deb > SHA256SUMS)
  cp "$out/restic-binary.sha256" /work/restic-transfer/
  cp "$out/source-commit.txt" /work/restic-transfer/
  cp "$out/go-release-sha256.txt" /work/restic-transfer/
  printf '%s\n' '{"classification":"SCOPED_RESTIC_PATCHED_GO_REBUILD","go":"1.27.5","restic":"0.20.0","previous_repository_restore":"PASS","new_backup_previous_reader":"PASS","full_candidate_scan":"NOT_RUN","release_authorized":false}' | tee "$out/report.json"
  ;;
*) exit 2;;
esac
