#!/bin/bash
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
out="$(pwd)/restic-evidence"
new="$out/publisher-restic/restic"
test -x "$new"
apt-get -y --no-remove --no-install-recommends install restic
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/source"
printf '%s\n' 'synthetic invoice 15.00 USD' > "$work/source/folio.txt"
python3.14 - "$work" <<'PY'
import pathlib, secrets, sys
p=pathlib.Path(sys.argv[1])
(p/"source"/"fixture.bin").write_bytes(bytes(range(256))*4096)
(p/"password").write_text(secrets.token_urlsafe(32))
PY
export RESTIC_PASSWORD_FILE="$work/password"
/usr/bin/restic version | tee "$out/old-version.txt"
/usr/bin/restic -r "$work/backup" init > "$out/old-init.txt"
/usr/bin/restic -r "$work/backup" backup "$work/source" > "$out/old-backup.txt"
/usr/bin/restic -r "$work/backup" check --read-data > "$out/old-check.txt"
"$new" -r "$work/backup" check --read-data > "$out/cross-check.txt"
"$new" -r "$work/backup" restore latest --target "$work/cross-restore" > "$out/cross-restore.txt"
cmp "$work/source/folio.txt" "$work/cross-restore$work/source/folio.txt"
cmp "$work/source/fixture.bin" "$work/cross-restore$work/source/fixture.bin"
printf '%s\n' 'second synthetic invoice 17.00 USD' >> "$work/source/folio.txt"
"$new" -r "$work/backup" backup "$work/source" > "$out/new-backup.txt"
"$new" -r "$work/backup" check --read-data > "$out/new-check.txt"
"$new" -r "$work/backup" restore latest --target "$work/new-restore" > "$out/new-restore.txt"
cmp "$work/source/folio.txt" "$work/new-restore$work/source/folio.txt"
cmp "$work/source/fixture.bin" "$work/new-restore$work/source/fixture.bin"
apt-get -y remove restic
test ! -e /usr/bin/restic
install -m 0755 "$new" /usr/local/bin/restic
hash -r
cmp "$new" "$(command -v restic)"
apt-get check
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > foundation-evidence/dpkg-inventory.tsv
printf '%s\n' '{"classification":"SCOPED_ENCRYPTED_BACKUP_COMPATIBILITY","cross_version_restore":"PASS","new_snapshot_restore":"PASS","byte_exact":"PASS","superseded_binary_removed":true,"release_authorized":false}' | tee "$out/backup-compatibility.json"
