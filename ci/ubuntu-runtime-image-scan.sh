#!/bin/bash
# Defensive scan of the locally built disposable runtime image only.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$#" = 2 && test "$1" = lifeline-ubuntu-runtime:qualification
image="$1"; out="$2"
mkdir -p "$out"; out=$(realpath "$out")
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir "$work/input" "$work/scanner"
# Official release qualification: run 49899859376, immutable release hashes
# and identical scanner versions. Complete archive and unfiltered reports.
docker image inspect --format '{{.Id}}' "$image" > "$out/image-id.txt"
docker image inspect --format '{{.Config.User}}' "$image" | grep -qx lifeline
runtime=(docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh "$image")
"${runtime[@]}" -ec 'test "$(id -u)" != 0; dpkg-query -W -f='"'"'${binary:Package}\t${Version}\t${db:Status-Status}\n'"'"'' > "$out/dpkg.tsv"
"${runtime[@]}" -ec 'python -c "import importlib.metadata,json;print(json.dumps({d.metadata[\"Name\"]:d.version for d in importlib.metadata.distributions()}))"' > "$out/python-inventory.json"
"${runtime[@]}" -ec 'sha256sum /usr/bin/mount /usr/bin/umount /usr/bin/findmnt /usr/bin/unshare /usr/bin/restic /opt/node/bin/node 2>/dev/null || sha256sum /usr/bin/mount /usr/bin/umount /usr/bin/findmnt /usr/bin/unshare /usr/bin/restic' > "$out/runtime-binary-sha256.txt"
runtime_rc=0
"${runtime[@]}" -ec 'python -m pip check; python -c "import frappe,erpnext,MySQLdb,lifeline_hospitality; print(\"Native imports PASS\")"; node --version; ffmpeg -version; restic version; mariadb --version; redis-server --version' > "$out/runtime.log" 2>&1 || runtime_rc=$?
printf '%s\n' "$runtime_rc" > "$out/runtime-exit.txt"
docker save -o "$work/input/image.tar" "$image"
sha256sum "$work/input/image.tar" | cut -d ' ' -f 1 > "$out/archive-sha256.txt"
bash ci/verified-scanner-release.sh "$work/input/image.tar" "$out" "$work/scanner"
# Bind the archive to the same image before and after scanning.
test "$(docker image inspect --format '{{.Id}}' "$image")" = "$(cat "$out/image-id.txt")"
printf '%s  %s\n' "$(cat "$out/archive-sha256.txt")" "$work/input/image.tar" | sha256sum -c -
# Capture the build receipt only from this exact disposable image. Do not
# change production users, packages or scanner settings.
if "${runtime[@]}" -ec 'test -f /usr/share/doc/lifeline-shadow-provenance/version.txt'; then
  proof="$out/shadow-provenance"
  mkdir "$proof"
  cp "$out/image-id.txt" "$proof/image-id.txt"
  "${runtime[@]}" -ec 'cat /usr/share/doc/lifeline-shadow-provenance/version.txt' > "$proof/version.txt"
  for p in passwd login.defs; do
    for suffix in apt-metadata.txt deb-sha256.txt download-md5sums.txt; do
      "${runtime[@]}" -ec 'cat "/usr/share/doc/lifeline-shadow-provenance/$1-$2"' sh "$p" "$suffix" > "$proof/$p-$suffix"
    done
    "${runtime[@]}" -ec 'count=0; for f in /var/lib/dpkg/info/"$1".md5sums /var/lib/dpkg/info/"$1":*.md5sums; do if [ -f "$f" ]; then cat "$f"; count=$((count+1)); fi; done; test "$count" = 1' sh "$p" > "$proof/$p-installed-md5sums.txt"
  done
  verify_rc=0
  docker run --rm --network none --read-only --user 0:0 --cap-drop ALL --security-opt no-new-privileges --entrypoint /usr/bin/dpkg "$image" -V passwd login.defs > "$proof/dpkg-verify.txt" 2>&1 || verify_rc=$?
  printf '%s\n' "$verify_rc" > "$proof/dpkg-verify-exit.txt"
  test "$(docker image inspect --format '{{.Id}}' "$image")" = "$(cat "$proof/image-id.txt")"
fi
python3 ci/verify_ubuntu_runtime_image.py "$out"
