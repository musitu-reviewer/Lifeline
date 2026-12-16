#!/bin/sh
# Disposable Ubuntu job only. No deployment, no live data, no privileged mounts.
set -eu
. /etc/os-release
[ "$ID" = ubuntu ] && [ "$VERSION_ID" = 26.04 ]
mkdir -p foundation-evidence
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false update
apt-get -y --no-remove upgrade
apt-get -y --no-remove --no-install-recommends install python3.14 libxml2-16 libxml2-utils util-linux mount login libuuid1 libblkid1 libmount1 libsmartcols1 bsdutils e2fsprogs pamtester lastlog2 liblastlog2-2 libpam-lastlog2
apt-get check
native_rc=0
bash ci/p0-native-functions.sh || native_rc=$?
case "$native_rc" in
  0) ;;
  3) python3.14 - <<'PY'
import json,pathlib
r=json.loads(pathlib.Path("foundation-evidence/native-system/report.json").read_text())
assert r["mount_namespace"]=="NOT_RUN_RUNNER_NAMESPACE_UNAVAILABLE"
assert r["lastlog2_equivalence"]=="PASS_PAM_SESSION_AND_LIBRARY_READ_WRITE"
assert r["release_authorized"] is False
print("Mount gate remains failed; collect independent package evidence only.")
PY
  ;;
  *) exit "$native_rc" ;;
esac
dpkg --audit > foundation-evidence/dpkg-audit.txt
test ! -s foundation-evidence/dpkg-audit.txt
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > foundation-evidence/dpkg-inventory.tsv
for p in libxml2-16 libxml2-utils; do
  dpkg --compare-versions "$(dpkg-query -W -f='${Version}' "$p")" ge '2.15.2+dfsg-0.1ubuntu0.3'
done
for p in util-linux mount libuuid1 libblkid1 libmount1 libsmartcols1 lastlog2 liblastlog2-2 libpam-lastlog2; do
  dpkg --compare-versions "$(dpkg-query -W -f='${Version}' "$p")" ge '2.41.3-3ubuntu2.4'
done
f=$(mktemp); trap 'rm -f "$f"' EXIT
printf '%s\n' '<folio><currency>USD</currency><amount>15.00</amount></folio>' > "$f"
xmllint --nonet --noout "$f"
test "$(xmllint --nonet --xpath 'string(/folio/amount)' "$f")" = '15.00'
ldd "$(command -v xmllint)" > foundation-evidence/xmllint-linkage.txt
grep 'libxml2.so.16' foundation-evidence/xmllint-linkage.txt
mount --version > foundation-evidence/mount-version.txt
findmnt -T / > foundation-evidence/findmnt-root.txt
python3.14 - <<'PY'
import ctypes,json,pathlib,uuid
xml=ctypes.CDLL('libxml2.so.16');xml.xmlInitParser()
u=ctypes.CDLL('libuuid.so.1');buf=(ctypes.c_ubyte*16)();u.uuid_generate_random(buf)
value=uuid.UUID(bytes=bytes(buf));assert value.version==4
maps=pathlib.Path('/proc/self/maps').read_text().splitlines()
assert any('libxml2.so.16' in x for x in maps) and any('libuuid.so.1' in x for x in maps)
pathlib.Path('foundation-evidence/native-library-mappings.txt').write_text('\n'.join(x for x in maps if 'libxml2.so.16' in x or 'libuuid.so.1' in x)+'\n')
r={'classification':'SCOPED_NATIVE_UBUNTU_P0_PROBE','native_xml_uuid':'PASS','filesystem_discovery':'PASS','same_candidate_system_functions':'SEE_P0_SYSTEM_REPORT','independent_scanners':'NOT_RUN','release_authorized':False}
pathlib.Path('foundation-evidence/p0-native.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
PY
