#!/bin/bash
# Exact accepted synthetic image archive rehearsal; no customer deployment.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$GITHUB_WORKFLOW" = 'Hospitality V4 Ubuntu patched service image integration'
test "$GITHUB_JOB" = exact_python_install
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$#" = 2
out=$(realpath "$1")
expected="$2"
test "$out" = "$PWD/python-integration-evidence"
test "$expected" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
work=$(mktemp -d)
trap 'rm -rf "$work"; docker image rm lifeline-archive-rehearsal:qualification >/dev/null 2>&1 || true' EXIT
python3 ci/verify_combined_evidence.py "$out" > "$work/combined-verification.json"
# Verify the accepted image rather than building an installer from a new tag.
# Retain one exact export only in the isolated runner until distribution rights
# and independent release approval exist. Do not upload image layers publicly.
if docker image inspect lifeline-archive-rehearsal:qualification >/dev/null 2>&1; then exit 1; fi
docker tag "$expected" lifeline-archive-rehearsal:qualification
docker save lifeline-archive-rehearsal:qualification | gzip -n > "$work/runtime-image.tar.gz"
gzip -t "$work/runtime-image.tar.gz"
sha256sum "$work/runtime-image.tar.gz" > "$work/archive.sha256"
docker image rm lifeline-archive-rehearsal:qualification
gzip -dc "$work/runtime-image.tar.gz" | docker load
test "$expected" = "$(docker image inspect --format '{{.Id}}' lifeline-archive-rehearsal:qualification)"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh lifeline-archive-rehearsal:qualification -ec 'test "$(id -u)" != 0; python -m pip check; python -c "import frappe,erpnext,lifeline_hospitality,cv2"; /work/bench-venv/bin/bench --version; node --version; yarn --version; restic version; mariadb --version; redis-server --version' > "$work/reimport-smoke.txt"
sha256sum -c "$work/archive.sha256"
python3 - "$out" "$work" "$expected" "$GITHUB_SHA" <<'PY'
import json,pathlib,sys,hashlib
sys.path.insert(0,"ci")
from runtime_license_inventory import summarize
from collect_release_dossier import digest
out,work=map(pathlib.Path,sys.argv[1:3])
image,commit=sys.argv[3:]
review=json.loads((work/"combined-verification.json").read_text())
assert review["image_id"]==image and review["finance"]==review["browser"]=="PASS"
assert review["same_host_restore"]=="PASS" and all(c=={"critical":0,"high":0} for c in review["security"].values())
licenses=summarize(json.loads((out/"runtime-image/syft.json").read_text()))
licenses["source_sbom_sha256"]=digest(out/"runtime-image/syft.json")
(out/"runtime-license-inventory.json").write_text(json.dumps(licenses,indent=2)+"\n")
(out/"combined-independent-verification.json").write_bytes((work/"combined-verification.json").read_bytes())
(out/"runtime-archive-reimport-smoke.txt").write_bytes((work/"reimport-smoke.txt").read_bytes())
report={"classification":"SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE","source_commit":commit,"image_id":image,"archive_sha256":digest(work/"runtime-image.tar.gz"),"archive_bytes":(work/"runtime-image.tar.gz").stat().st_size,"accepted_evidence_manifest_sha256":digest(out/"SHA256SUMS"),"archive_integrity":"PASS","same_daemon_reimport":"PASS","offline_nonroot_smoke":"PASS","full_image_binary_uploaded":False,"independent_host":"NOT_RUN","distribution_rights":"REVIEW_REQUIRED","production_key_custody":"NOT_RUN","release_authorized":False}
(out/"runtime-package-rehearsal.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
PY
