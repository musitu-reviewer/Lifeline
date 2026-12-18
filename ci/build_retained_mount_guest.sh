#!/bin/bash
# Create a minimal guest image, not a privileged container or host namespace.
set -euo pipefail
cd /qualification
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root"/{bin,dev,proc,sys,tmp,usr/bin,run,mnt}
cp "$(command -v busybox)" "$root/bin/busybox"
record() {
  local binary="$1" src="$2" guest="$3" canonical digest copied bytes
  canonical=$(readlink -f "$src")
  test -f "$canonical"
  digest=$(sha256sum "$canonical" | cut -d' ' -f1)
  copied=$(sha256sum "$root$guest" | cut -d' ' -f1)
  test "$copied" = "$digest"
  bytes=$(stat -c %s "$root$guest")
  printf '%s\t%s\t%s\t%s\t%s\n' "$binary" "$canonical" "$guest" "$digest" "$bytes" >> /qualification/mount-closure.tsv
  printf '%s  %s\n' "$digest" "$guest" >> "$root/closure.sha256"
}
: > /qualification/mount-closure.tsv
: > "$root/closure.sha256"
for binary in mount umount findmnt unshare; do
  p=$(command -v "$binary")
  install -D -m 755 "$p" "$root/usr/bin/$binary"
  record "$binary" "$p" "/usr/bin/$binary"
  ldd "$p" > "/qualification/$binary-ldd.txt"
  if grep -Fq 'not found' "/qualification/$binary-ldd.txt"; then exit 1; fi
  while IFS= read -r lib; do
    test -f "$lib"
    cp -L --parents "$lib" "$root"
    record "$binary" "$lib" "$lib"
  done < <(awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' "/qualification/$binary-ldd.txt" | sort -u)
done
sort -u "$root/closure.sha256" -o "$root/closure.sha256"
cat > "$root/init" <<'INIT'
#!/bin/busybox sh
export PATH=/usr/bin:/bin
fail() { echo "LIFELINE_GUEST_MOUNT_RESULT=FAIL"; /bin/busybox poweroff -f; }
echo LIFELINE_GUEST_STARTED
/bin/busybox sha256sum -c /closure.sha256 || fail
echo LIFELINE_GUEST_CLOSURE_READBACK=PASS
/bin/busybox mount -t proc proc /proc || fail
/bin/busybox mount -t sysfs sysfs /sys || fail
/bin/busybox mount -t devtmpfs devtmpfs /dev || fail
/usr/bin/mount --version || fail
/usr/bin/unshare --mount --propagation private /bin/busybox sh -eu -c '
  /bin/busybox mkdir /mnt/probe
  /usr/bin/mount -t tmpfs -o size=1m,nosuid,nodev,noexec tmpfs /mnt/probe
  test "$(/usr/bin/findmnt -n -o FSTYPE --target /mnt/probe)" = tmpfs
  printf "mount-fixture" > /mnt/probe/marker
  test "$(/bin/busybox cat /mnt/probe/marker)" = mount-fixture
  /usr/bin/umount /mnt/probe
  test ! -e /mnt/probe/marker
' || fail
echo LIFELINE_GUEST_MOUNT_RESULT=PASS
/bin/busybox poweroff -f
INIT
chmod 755 "$root/init"
# fakeroot records console device metadata in cpio without opening or creating
# an actual host device. All mount operations occur only in the QEMU guest.
fakeroot -- sh -ec 'cd "$1"; mknod -m 600 dev/console c 5 1; mknod -m 666 dev/null c 1 3; find . -print0 | cpio --null -o --format=newc --quiet | gzip -9 > /qualification/initramfs.cpio.gz' sh "$root"
dpkg-query -W -f='${binary:Package}\t${Version}\n' util-linux mount libmount1 > mount-package-versions.tsv
for x in mount umount findmnt unshare; do sha256sum "$root/usr/bin/$x"; done | sed "s|$root||g" > mount-binary-sha256.txt
sha256sum vmlinuz initramfs.cpio.gz > guest-input-sha256.txt
