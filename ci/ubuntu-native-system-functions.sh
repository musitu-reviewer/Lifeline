#!/bin/bash
# Actual isolated OS functionality, not full release or independent scan.
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
[ "$(id -u)" = 0 ]
. /etc/os-release
[ "$ID" = ubuntu ] && [ "$VERSION_ID" = 26.04 ]
out="$PWD/native-system-evidence"; mkdir -p "$out"
export DEBIAN_FRONTEND=noninteractive
apt-get -y --no-remove upgrade
apt-get -y --no-remove --no-install-recommends install util-linux mount login libuuid1 libblkid1 libmount1 e2fsprogs pamtester python3.14
apt-get check
work=$(mktemp -d /tmp/lifeline-system.XXXXXXXX)
cleanup() {
  if [ "${created_user:-0}" = 1 ]; then userdel lifeline_ci_auth || true; fi
  rm -f /etc/pam.d/lifeline-fixture
  rm -rf "$work"
}
trap cleanup EXIT
# Verify actual filesystem metadata and recovery tools on a bounded regular file.
truncate -s 32M "$work/fixture.ext4"
mkfs.ext4 -q -F "$work/fixture.ext4"
blkid -p -o export "$work/fixture.ext4" > "$out/filesystem-metadata.txt"
grep -qx 'TYPE=ext4' "$out/filesystem-metadata.txt"
fs_uuid=$(blkid -p -s UUID -o value "$work/fixture.ext4")
python3.14 - "$fs_uuid" <<'PY'
import sys,uuid
assert uuid.UUID(sys.argv[1]).version==4
PY
e2fsck -f -n "$work/fixture.ext4" > "$out/filesystem-check.txt" 2>&1
lsblk --json > "$out/block-discovery.json"
findmnt --json --target / > "$out/mount-discovery.json"
# Actual local PAM authentication with a dedicated disposable account/service.
test ! -e /etc/pam.d/lifeline-fixture
if id lifeline_ci_auth >/dev/null 2>&1; then echo 'Unexpected existing fixture user' >&2; exit 1; fi
useradd --no-create-home --shell /bin/sh lifeline_ci_auth
created_user=1
password=$(python3.14 -c 'import secrets;print(secrets.token_urlsafe(32))')
printf 'lifeline_ci_auth:%s\n' "$password" | chpasswd
printf '%s\n' 'auth required pam_unix.so' 'account required pam_unix.so' > /etc/pam.d/lifeline-fixture
printf '%s\n' "$password" | pamtester lifeline-fixture lifeline_ci_auth authenticate acct_mgmt > "$out/pam-positive.txt" 2>&1
if printf '%s\n' 'incorrect-test-password' | pamtester lifeline-fixture lifeline_ci_auth authenticate > "$out/pam-negative.txt" 2>&1; then
  echo 'Incorrect password accepted by test PAM service' >&2; exit 1
fi
unset password
runuser -u lifeline_ci_auth -- id > "$out/account-transition.txt"
# Only use a mount namespace that the runner permits. Never alter its privileges.
mount_state=NOT_RUN_RUNNER_NAMESPACE_UNAVAILABLE
mkdir "$work/mountpoint"
if unshare --user --map-root-user --mount --propagation private true > "$out/mount-namespace.txt" 2>&1; then
  unshare --user --map-root-user --mount --propagation private sh -eu -c '
    mount -t tmpfs -o size=1m,nosuid,nodev,noexec tmpfs "$1"
    trap "umount \"$1\"" EXIT
    test "$(findmnt -n -o FSTYPE --target "$1")" = tmpfs
    printf test > "$1/probe"
    test "$(cat "$1/probe")" = test
    umount "$1"
    trap - EXIT
  ' sh "$work/mountpoint"
  mount_state=PASS
fi
apt-cache policy liblastlog2-2 lastlog2 > "$out/lastlog2-availability.txt"
lastlog_state=NOT_ESTABLISHED
if command -v lastlog2 >/dev/null 2>&1; then lastlog2 --help > "$out/lastlog2-help.txt"; lastlog_state=CLI_PRESENT_FUNCTIONAL_EQUIVALENCE_NOT_RUN; fi
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/dpkg-inventory.tsv"
python3.14 - "$out" "$mount_state" "$lastlog_state" <<'PY'
import json,pathlib,sys
out=pathlib.Path(sys.argv[1])
r={"classification":"SCOPED_NATIVE_OS_FUNCTIONS","filesystem_metadata_uuid":"PASS","filesystem_consistency":"PASS","pam_correct_password":"PASS","pam_wrong_password_rejected":"PASS","account_transition":"PASS","mount_namespace":sys.argv[2],"lastlog2_equivalence":sys.argv[3],"independent_scanners":"NOT_RUN","release_authorized":False}
(out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
PY
