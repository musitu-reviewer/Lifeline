#!/bin/bash
# Actual isolated OS functionality, not full release or independent scan.
set -euo pipefail
umask 077
if [ "${GITHUB_ACTIONS:-}" = true ]; then
  python3.14 ci/github_qualification_context.py ubuntu_p0_dual_scan
else
  [ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
fi
[ "$(id -u)" = 0 ]
. /etc/os-release
[ "$ID" = ubuntu ] && [ "$VERSION_ID" = 26.04 ]
out="$PWD/foundation-evidence/native-system"; mkdir -p "$out"
export DEBIAN_FRONTEND=noninteractive
work=$(mktemp -d /tmp/lifeline-system.XXXXXXXX)
cleanup() {
  if [ "${created_user:-0}" = 1 ]; then userdel lifeline_ci_auth || true; fi
  if [ "${created_pam:-0}" = 1 ]; then rm -f /etc/pam.d/lifeline-fixture; fi
  rm -rf "$work"
}
trap cleanup EXIT
set -E
trap 'printf "P0 native function failed at line %s (exit %s)\n" "$LINENO" "$?" >&2; for f in filesystem-check.txt pam-positive.txt pam-negative.txt mount-namespace.txt lastlog2-pam-readback.txt lastlog2-cli-linkage.txt lastlog2-pam-linkage.txt; do if [ -f "$out/$f" ]; then printf "Evidence: %s\n" "$f"; tail -n 12 "$out/$f"; fi; done' ERR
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
echo "Filesystem metadata and consistency verified"
lsblk --json > "$out/block-discovery.json"
findmnt --json --target / > "$out/mount-discovery.json"
# Actual local PAM authentication with a dedicated disposable account/service.
test ! -e /etc/pam.d/lifeline-fixture
if id lifeline_ci_auth >/dev/null 2>&1; then echo 'Unexpected existing fixture user' >&2; exit 1; fi
useradd --no-create-home --shell /bin/sh lifeline_ci_auth
created_user=1
password=$(python3.14 -c 'import secrets;print(secrets.token_urlsafe(32))')
printf 'lifeline_ci_auth:%s\n' "$password" | chpasswd
printf '%s\n' 'auth required pam_unix.so' 'account required pam_unix.so' "session required pam_lastlog2.so silent database=$work/pam-lastlog2.db" > /etc/pam.d/lifeline-fixture
created_pam=1
before=$(date +%s)
printf '%s\n' "$password" | pamtester lifeline-fixture lifeline_ci_auth authenticate acct_mgmt open_session close_session > "$out/pam-positive.txt" 2>&1
after=$(date +%s)
cat "$out/pam-positive.txt"
test -s "$work/pam-lastlog2.db" || { echo "PAM session did not create its isolated lastlog2 database" >&2; exit 1; }
echo "PAM session and lastlog2 database verified"
if printf '%s\n' 'incorrect-test-password' | pamtester lifeline-fixture lifeline_ci_auth authenticate > "$out/pam-negative.txt" 2>&1; then
  echo 'Incorrect password accepted by test PAM service' >&2; exit 1
fi
unset password
echo "Incorrect authentication rejected"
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
echo "Mount namespace result: $mount_state"
# Preserve the remaining independent native checks even when the runner cannot mount.
# The missing mount is still a failing gate, reported after the evidence is written.
lastlog2 -d "$work/pam-lastlog2.db" -u lifeline_ci_auth > "$out/lastlog2-pam-readback.txt"
grep -q 'lifeline_ci_auth' "$out/lastlog2-pam-readback.txt"
ldd "$(command -v lastlog2)" > "$out/lastlog2-cli-linkage.txt"
grep -q 'liblastlog2.so.2' "$out/lastlog2-cli-linkage.txt"
pam_module=$(dpkg -L libpam-lastlog2 | grep '/pam_lastlog2\.so$')
test -f "$pam_module"
ldd "$pam_module" > "$out/lastlog2-pam-linkage.txt"
grep -q 'liblastlog2.so.2' "$out/lastlog2-pam-linkage.txt"
# PAM modules can resolve host PAM symbols without a direct DT_NEEDED entry.
# Verify the actual session above and loading under the host PAM ABI, not an assumed link layout.
python3.14 - "$pam_module" > "$out/lastlog2-pam-abi.txt" <<'PY'
import ctypes as C, sys
host=C.CDLL('libpam.so.0', mode=C.RTLD_GLOBAL)
assert host.pam_start and host.pam_end
module=C.CDLL(sys.argv[1])
assert module.pam_sm_open_session and module.pam_sm_close_session
print('Host PAM ABI and module session entry points available')
PY
python3.14 - "$work" "$before" "$after" <<'PY'
import ctypes as C,pathlib,sys
root=pathlib.Path(sys.argv[1])
ll=C.CDLL('liblastlog2.so.2')
ll.ll2_new_context.argtypes=[C.c_char_p];ll.ll2_new_context.restype=C.c_void_p
ll.ll2_unref_context.argtypes=[C.c_void_p];ll.ll2_unref_context.restype=None
pstr=C.POINTER(C.c_char_p)
ll.ll2_read_entry.argtypes=[C.c_void_p,C.c_char_p,C.POINTER(C.c_int64),pstr,pstr,pstr,pstr];ll.ll2_read_entry.restype=C.c_int
ll.ll2_write_entry.argtypes=[C.c_void_p,C.c_char_p,C.c_int64,C.c_char_p,C.c_char_p,C.c_char_p,pstr];ll.ll2_write_entry.restype=C.c_int
libc=C.CDLL(None);libc.free.argtypes=[C.c_void_p];libc.free.restype=None
user=b'lifeline_ci_auth'
def read(ctx):
    stamp=C.c_int64();tty=C.c_char_p();host=C.c_char_p();service=C.c_char_p();err=C.c_char_p()
    try:
        assert ll.ll2_read_entry(ctx,user,C.byref(stamp),C.byref(tty),C.byref(host),C.byref(service),C.byref(err))==0
        return stamp.value,tty.value,host.value,service.value
    finally:
        for item in (tty,host,service,err):
            if C.cast(item,C.c_void_p).value: libc.free(C.cast(item,C.c_void_p))
ctx=ll.ll2_new_context(str(root/'pam-lastlog2.db').encode())
assert ctx
try:
    stamp,_,_,service=read(ctx)
    assert int(sys.argv[2])<=stamp<=int(sys.argv[3]), 'Actual PAM timestamp mismatch'
    assert service==b'lifeline-fixture', 'Actual PAM service mismatch'
finally: ll.ll2_unref_context(ctx)
ctx=ll.ll2_new_context(str(root/'library-lastlog2.db').encode())
assert ctx
try:
    err=C.c_char_p()
    try:
        assert ll.ll2_write_entry(ctx,user,2208988800,b'fixture-tty',b'localhost',b'lifeline-library',C.byref(err))==0
    finally:
        if C.cast(err,C.c_void_p).value: libc.free(C.cast(err,C.c_void_p))
    assert read(ctx)==(2208988800,b'fixture-tty',b'localhost',b'lifeline-library')
finally: ll.ll2_unref_context(ctx)
print('Actual PAM session logging and independent 64-bit lastlog2 read/write verified.')
PY
lastlog_state=PASS_PAM_SESSION_AND_LIBRARY_READ_WRITE
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/dpkg-inventory.tsv"
python3.14 - "$out" "$mount_state" "$lastlog_state" <<'PY'
import json,pathlib,sys
out=pathlib.Path(sys.argv[1])
r={"classification":"SCOPED_NATIVE_OS_FUNCTIONS","filesystem_metadata_uuid":"PASS","filesystem_consistency":"PASS","pam_correct_password":"PASS","pam_wrong_password_rejected":"PASS","account_transition":"PASS","mount_namespace":sys.argv[2],"lastlog2_equivalence":sys.argv[3],"independent_scanners":"NOT_RUN","release_authorized":False}
(out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
PY

if [ "$mount_state" != PASS ]; then
  echo "Actual isolated mount not available; native gate remains failed" >&2
  exit 3
fi
