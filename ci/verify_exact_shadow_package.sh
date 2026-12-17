#!/bin/bash
# Capture exact-image package integrity against previously authenticated publisher bytes.
# Disposable GitHub runner only; never modifies the tested image.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
case "$GITHUB_REF|$GITHUB_WORKFLOW|$GITHUB_JOB" in
  'refs/heads/integration/hospitality-v4-github-20261216|Hospitality V4 Ubuntu patched service image integration|exact_python_install'|'refs/heads/qualification/phase1-residual-risk-20261217|Hospitality V4 scoped residual risk regression|policy'|'refs/heads/qualification/phase1-cumulative-proof-readback-20261217|Hospitality V4 scoped package verifier environment|policy') ;;
  *) exit 1;;
esac
test "$#" = 2
image="$1"; out=$(realpath "$2")
test "$image" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
test "$image" = "$(cat "$out/image-id.txt")"
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
chmod 755 "$work"
mkdir "$work/debs"
chmod 777 "$work/debs"
# Download only public, exact-version packages using authenticated APT metadata.
docker run --rm --platform linux/amd64 --cap-drop ALL --cap-add SETUID --cap-add SETGID --cap-add CHOWN --cap-add DAC_OVERRIDE --security-opt no-new-privileges -v "$work/debs:/debs:rw" -w /debs --entrypoint /bin/sh ubuntu@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd -ec '
  apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false -o APT::Update::Error-Mode=any update
  apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false download "passwd=1:4.17.4-2ubuntu3.2" "login.defs=1:4.17.4-2ubuntu3.2"
'
runtime=(docker run --rm --network none --read-only --user 0:0 --env HOME=/root --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/sh "$image")
for p in passwd login.defs; do
  case "$p" in
    passwd) hash=ad891409b350fd1948436d4fb8d81fc01c639e49105bce1cc4a6a5dd39e0f392;;
    login.defs) hash=c30acd71f93b9d48b32cbbfc19838639e06fc375ecddc63a9cac92010576d031;;
  esac
  files=("$work/debs/$p"_*.deb)
  test "${#files[@]}" = 1
  printf '%s  %s\n' "$hash" "${files[0]}" | sha256sum -c -
  test "$(dpkg-deb -f "${files[0]}" Package)" = "$p"
  test "$(dpkg-deb -f "${files[0]}" Version)" = '1:4.17.4-2ubuntu3.2'
  dpkg-deb --control "${files[0]}" "$work/$p-control"
  "${runtime[@]}" -ec 'dpkg-query --control-show "$1" md5sums' sh "$p" > "$work/$p-installed-md5sums"
  cmp "$work/$p-control/md5sums" "$work/$p-installed-md5sums" || { echo "Signed control metadata mismatch: $p" >&2; exit 1; }
  echo "Signed control metadata matches: $p"
done
verify_rc=0
"${runtime[@]}" -ec 'dpkg -V passwd login.defs' > "$work/dpkg-verify.txt" 2>&1 || verify_rc=$?
# Preserve only verification status and package-file diagnostic output from
# the disposable synthetic runtime. Do not copy account databases or secrets.
printf '%s\n' "$verify_rc" > "$out/shadow-dpkg-verify-exit.txt"
cp "$work/dpkg-verify.txt" "$out/shadow-dpkg-verify-output.txt"
if [ "$verify_rc" != 0 ] || [ -s "$work/dpkg-verify.txt" ]; then
  printf 'Package verification failed (exit=%s):\n' "$verify_rc" >&2
  cat "$work/dpkg-verify.txt" >&2
  exit 1
fi
test "$image" = "$(docker image inspect --format '{{.Id}}' lifeline-ubuntu-runtime:qualification)"
python3 - "$image" "$out" "$work" <<'PY'
import hashlib,json,pathlib,sys
image,out,work=sys.argv[1],pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3])
sys.path.insert(0,'ci')
from phase1_risk import HASHES,VERSION
proof={'classification':'SCOPED_EXACT_IMAGE_SHADOW_PACKAGE_INTEGRITY_NOT_RELEASE',
       'image_id':image,'publisher_notice':'USN-9867-1','version':VERSION,
       'signed_package_sha256':HASHES,'installed_control_metadata_match':True,
       'control_md5sums_sha256':{p:hashlib.sha256((work/(p+'-installed-md5sums')).read_bytes()).hexdigest() for p in HASHES},
       'dpkg_verify_exit':0,'dpkg_verify_output':'','release_authorized':False}
(out/'shadow-package-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
PY
