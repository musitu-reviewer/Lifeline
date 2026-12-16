#!/bin/bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
out=$(realpath "$1")
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir "$work/input" "$work/trivy" "$work/grype" "$work/tmp"
trivy='docker.io/aquasec/trivy@sha256:2549d88efbca87517ad102cbd43e741624b5ecd04cb86fa17798774f5a80844c'
syft='docker.io/anchore/syft@sha256:9c2563b5fb56e9f5e9cb5b6cf10b9ab0dc6a6d1c1b1e24165bcdf9c8c85a9584'
grype='docker.io/anchore/grype@sha256:f51a9094a94d5842328a89f11175dfbec7ca7cf148c7fdd0030d1747cff7df7f'
printf '%s\n' "$trivy" "$syft" "$grype" > "$out/scanner-images.txt"
for scanner in "$trivy" "$syft" "$grype"; do docker pull --platform linux/amd64 "$scanner"; done
scan=(docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$work/tmp:/tmp:rw" -e HOME=/tmp -e TMPDIR=/tmp)
for scope in baseline candidate; do
  if [ "$scope" = baseline ]; then image=lifeline-node-bench:qualification; opts=(); auto=true
  else image=lifeline-npm-tar:qualification; opts=(--skip-db-update --skip-java-db-update); auto=false; fi
  dest="$out/$scope"; mkdir "$dest"
  docker image inspect --format '{{.Id}}' "$image" > "$dest/image-id.txt"
  docker save -o "$work/input/image.tar" "$image"
  sha256sum "$work/input/image.tar" | cut -d ' ' -f 1 > "$dest/archive-sha256.txt"
  "${scan[@]}" -v "$work/input:/input:ro" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache image --input /input/image.tar --scanners vuln --list-all-pkgs --ignorefile /dev/null "${opts[@]}" --format json > "$dest/trivy.json"
  "${scan[@]}" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache --version > "$dest/trivy-version.txt"
  "${scan[@]}" -v "$work/input:/input:ro" "$syft" scan docker-archive:/input/image.tar -o syft-json > "$dest/syft.json"
  "${scan[@]}" -v "$dest:/reports:ro" -v "$work/grype:/cache" -e GRYPE_DB_CACHE_DIR=/cache -e GRYPE_DB_AUTO_UPDATE="$auto" "$grype" sbom:/reports/syft.json -o json > "$dest/grype.json"
  "${scan[@]}" -v "$work/grype:/cache" -e GRYPE_DB_CACHE_DIR=/cache -e GRYPE_DB_AUTO_UPDATE=false "$grype" db status -o json > "$dest/grype-db.json"
  rm "$work/input/image.tar"
done
python3 ci/verify_npm_tar_qualification.py "$out"
