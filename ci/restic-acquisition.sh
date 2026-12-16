#!/bin/bash
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
out="$(pwd)/restic-evidence"
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'printf "Restic acquisition failed at line %s\n" "$LINENO" >&2; for f in key-import.txt signature-diagnostic.txt signature.txt; do if [ -f "$out/publisher-restic/$f" ]; then cat "$out/publisher-restic/$f"; fi; done' ERR
set -E
# Distribution builds omit self-update. Verify the fixed official release
# against its detached signature and the publisher's documented full fingerprint.
# Public artifact downloads only; no GitHub account or source-control dependency.
mkdir -p "$out/publisher-restic" "$work/gnupg" "$work/release"
chmod 700 "$work/gnupg"
apt-get -y --no-remove --no-install-recommends install curl gnupg bzip2 ca-certificates
export GNUPGHOME="$work/gnupg"
curl --fail --location --proto '=https' --proto-redir '=https' --silent --show-error https://restic.net/gpg-key-alex.asc -o "$work/release/key.asc"
gpg --batch --import "$work/release/key.asc" > "$out/publisher-restic/key-import.txt" 2>&1
cat "$out/publisher-restic/key-import.txt"
expected=CF8F18F2844575973F79D4E191A6868BD3F7A907
# The official key bundle includes multiple primary keys. Select only the
# documented release-signing fingerprint; do not trust order in the bundle.
fingerprint=$(gpg --batch --with-colons --fingerprint --list-keys "$expected" | awk -F: '$1=="fpr" && !seen {print $10;seen=1}')
test "$fingerprint" = "$expected"
printf '%s\n' "$fingerprint" | tee "$out/publisher-restic/key-fingerprint.txt"
for item in SHA256SUMS SHA256SUMS.asc restic_0.20.0_linux_amd64.bz2; do
  curl --fail --location --proto '=https' --proto-redir '=https' --silent --show-error "https://github.com/restic/restic/releases/download/v0.20.0/$item" -o "$work/release/$item"
done
gpg --batch --status-fd 1 --verify "$work/release/SHA256SUMS.asc" "$work/release/SHA256SUMS" > "$out/publisher-restic/signature.txt" 2> "$out/publisher-restic/signature-diagnostic.txt"
awk -v expected="$expected" '$1=="[GNUPG:]" && $2=="VALIDSIG" && ($3==expected || $NF==expected) {valid++} END {exit valid!=1}' "$out/publisher-restic/signature.txt"
(cd "$work/release"; awk '$2=="restic_0.20.0_linux_amd64.bz2" || $2=="*restic_0.20.0_linux_amd64.bz2" {print}' SHA256SUMS > selected.sha256; test "$(wc -l < selected.sha256)" -eq 1; sha256sum --check selected.sha256) | tee "$out/publisher-restic/acquisition.txt"
cp "$work/release/SHA256SUMS" "$work/release/SHA256SUMS.asc" "$out/publisher-restic/"
bzip2 -dc "$work/release/restic_0.20.0_linux_amd64.bz2" > "$out/publisher-restic/restic"
chmod 755 "$out/publisher-restic/restic"
unset GNUPGHOME
test -x "$out/publisher-restic/restic"
"$out/publisher-restic/restic" version | tee "$out/publisher-restic/version.txt"
grep -Eq '^restic 0\.20\.0([[:space:]]|$)' "$out/publisher-restic/version.txt"
sha256sum "$out/publisher-restic/restic" > "$out/publisher-restic/binary.sha256"

echo 'Publisher acquisition and executable version PASS; backup compatibility and scans not run.'
