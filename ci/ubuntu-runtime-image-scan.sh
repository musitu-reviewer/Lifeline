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
mkdir "$work/input" "$work/trivy" "$work/grype" "$work/tmp"
trivy='docker.io/aquasec/trivy@sha256:2549d88efbca87517ad102cbd43e741624b5ecd04cb86fa17798774f5a80844c'
syft='docker.io/anchore/syft@sha256:9c2563b5fb56e9f5e9cb5b6cf10b9ab0dc6a6d1c1b1e24165bcdf9c8c85a9584'
grype='docker.io/anchore/grype@sha256:f51a9094a94d5842328a89f11175dfbec7ca7cf148c7fdd0030d1747cff7df7f'
docker image inspect --format '{{.Id}}' "$image" > "$out/image-id.txt"
docker image inspect --format '{{.Config.User}}' "$image" | grep -qx lifeline
printf '%s\n' "$trivy" "$syft" "$grype" > "$out/scanner-images.txt"
for scanner in "$trivy" "$syft" "$grype"; do docker pull --platform linux/amd64 "$scanner"; done
runtime=(docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh "$image")
"${runtime[@]}" -ec 'test "$(id -u)" != 0; dpkg-query -W -f='"'"'${binary:Package}\t${Version}\t${db:Status-Status}\n'"'"'' > "$out/dpkg.tsv"
"${runtime[@]}" -ec 'python -c "import importlib.metadata,json;print(json.dumps({d.metadata[\"Name\"]:d.version for d in importlib.metadata.distributions()}))"' > "$out/python-inventory.json"
"${runtime[@]}" -ec 'sha256sum /usr/bin/mount /usr/bin/umount /usr/bin/findmnt /usr/bin/unshare /usr/bin/restic /opt/node/bin/node 2>/dev/null || sha256sum /usr/bin/mount /usr/bin/umount /usr/bin/findmnt /usr/bin/unshare /usr/bin/restic' > "$out/runtime-binary-sha256.txt"
runtime_rc=0
"${runtime[@]}" -ec 'python -m pip check; python -c "import frappe,erpnext,MySQLdb,lifeline_hospitality; print(\"Native imports PASS\")"; node --version; ffmpeg -version; restic version; mariadb --version; redis-server --version' > "$out/runtime.log" 2>&1 || runtime_rc=$?
printf '%s\n' "$runtime_rc" > "$out/runtime-exit.txt"
docker save -o "$work/input/image.tar" "$image"
sha256sum "$work/input/image.tar" | cut -d ' ' -f 1 > "$out/archive-sha256.txt"
scan=(docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$work/tmp:/tmp:rw" -e HOME=/tmp -e TMPDIR=/tmp)
"${scan[@]}" -v "$work/input:/input:ro" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache image --input /input/image.tar --scanners vuln --list-all-pkgs --ignorefile /dev/null --format json > "$out/trivy.json"
"${scan[@]}" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache --version > "$out/trivy-version.txt"
"${scan[@]}" -v "$work/input:/input:ro" "$syft" scan docker-archive:/input/image.tar -o syft-json > "$out/syft.json"
"${scan[@]}" -v "$out:/reports:ro" -v "$work/grype:/cache" -e GRYPE_DB_CACHE_DIR=/cache "$grype" sbom:/reports/syft.json -o json > "$out/grype.json"
"${scan[@]}" -v "$work/grype:/cache" -e GRYPE_DB_CACHE_DIR=/cache -e GRYPE_DB_AUTO_UPDATE=false "$grype" db status -o json > "$out/grype-db.json"
"${scan[@]}" -v "$work/input:/input:ro" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache image --input /input/image.tar --scanners secret --ignorefile /dev/null --format json > "$work/secret.json"
python3 - "$work/secret.json" "$out/secret-count.json" <<'PY'
import json,pathlib,sys
r=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert isinstance(r.get("Results"),list) and r["Results"]
n=sum(len(x.get("Secrets") or []) for x in r["Results"])
pathlib.Path(sys.argv[2]).write_text(json.dumps({"detected":n,"raw_matches_preserved":False})+"\n")
PY
python3 ci/verify_ubuntu_runtime_image.py "$out"
