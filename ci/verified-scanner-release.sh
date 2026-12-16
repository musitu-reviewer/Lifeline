#!/bin/bash
# Publisher release assets with immutable digest and size, not Docker Hub images.
# Only run inside the isolated engineering qualification environment.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$(id -u)" != 0
test "$#" = 3
archive=$(realpath "$1"); out=$(realpath "$2"); scratch=$(realpath "$3")
test -f "$archive" && test -d "$out" && test -d "$scratch"
test "$archive" != "$out" && test "$archive" != "$scratch"
mkdir "$scratch/scanner-bin" "$scratch/scanner-archives" "$scratch/scanner-home" "$scratch/scanner-trivy" "$scratch/scanner-grype"
bin="$scratch/scanner-bin"; downloads="$scratch/scanner-archives"
export HOME="$scratch/scanner-home" TMPDIR="$scratch/scanner-home"
# All destinations, sizes and SHA-256 values are fixed to the public publisher
# release records. No mutable installer or credential is passed to the scanner.
get_release() {
  local tool="$1" url="$2" digest="$3" size="$4" name
  name=${url##*/}
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 240 "$url" -o "$downloads/$name"
  test "$(stat -c '%s' "$downloads/$name")" = "$size"
  printf '%s  %s\n' "$digest" "$downloads/$name" | sha256sum -c - >&2
  tar -xzf "$downloads/$name" -C "$bin" -- "$tool"
  test -f "$bin/$tool" && test ! -L "$bin/$tool" && test -x "$bin/$tool"
  printf '%s\t%s\t%s\t%s\n' "$tool" "$url" "$digest" "$size" >> "$out/scanner-release-inputs.tsv"
}
get_release trivy https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6 53080331
get_release syft https://github.com/anchore/syft/releases/download/v1.57.2/syft_1.57.2_linux_amd64.tar.gz ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b 31486443
get_release grype https://github.com/anchore/grype/releases/download/v0.122.1/grype_0.122.1_linux_amd64.tar.gz f1ba7e2917ee1395618de20a98da0aa7c0fb1788927797651047c50502a37538 32723797
(cd "$bin" && sha256sum trivy syft grype) > "$out/scanner-binary-sha256.txt"
clean=(env -i PATH=/usr/bin:/bin HOME="$HOME" TMPDIR="$TMPDIR" GRYPE_DB_CACHE_DIR="$scratch/scanner-grype")
"${clean[@]}" "$bin/trivy" --version | tee "$out/trivy-engine-version.txt" | grep -Fx 'Version: 0.77.0'
"${clean[@]}" "$bin/syft" version | tee "$out/syft-engine-version.txt" | grep -E 'Version:[[:space:]]+1[.]57[.]2'
"${clean[@]}" "$bin/grype" version | tee "$out/grype-engine-version.txt" | grep -E 'Version:[[:space:]]+0[.]122[.]1'
# Only database acquisition is online. No image/archive is supplied in this step.
"${clean[@]}" "$bin/trivy" --cache-dir "$scratch/scanner-trivy" image --download-db-only
"${clean[@]}" "$bin/trivy" --cache-dir "$scratch/scanner-trivy" image --download-java-db-only
"${clean[@]}" "$bin/grype" db update
# Scan the complete Docker archive offline as the existing unprivileged UID,
# with no inherited credentials, supplementary groups, capabilities or socket.
# Fail closed if the runner cannot provide the network namespace.
offline=(sudo unshare --net -- setpriv --reuid="$(id -u)" --regid="$(id -g)" --clear-groups --no-new-privs env -i PATH=/usr/bin:/bin HOME="$HOME" TMPDIR="$TMPDIR" GRYPE_DB_CACHE_DIR="$scratch/scanner-grype" GRYPE_DB_AUTO_UPDATE=false)
"${offline[@]}" "$bin/trivy" --cache-dir "$scratch/scanner-trivy" image --input "$archive" --skip-db-update --skip-java-db-update --offline-scan --scanners vuln --list-all-pkgs --ignorefile /dev/null --format json > "$out/trivy.json"
"${offline[@]}" "$bin/trivy" --cache-dir "$scratch/scanner-trivy" --version > "$out/trivy-version.txt"
"${offline[@]}" "$bin/syft" scan "docker-archive:$archive" -o syft-json > "$out/syft.json"
"${offline[@]}" "$bin/grype" sbom:"$out/syft.json" -o json > "$out/grype.json"
"${offline[@]}" "$bin/grype" db status -o json > "$out/grype-db.json"
"${offline[@]}" "$bin/trivy" --cache-dir "$scratch/scanner-trivy" image --input "$archive" --skip-db-update --skip-java-db-update --offline-scan --scanners secret --ignorefile /dev/null --format json > "$scratch/secret.json"
python3 - "$scratch/secret.json" "$out/secret-count.json" <<'PY'
import json,pathlib,sys
r=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert isinstance(r.get("Results"),list) and r["Results"]
n=sum(len(x.get("Secrets") or []) for x in r["Results"])
pathlib.Path(sys.argv[2]).write_text(json.dumps({"detected":n,"raw_matches_preserved":False})+"\n")
PY
