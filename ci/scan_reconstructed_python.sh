#!/bin/bash
# Full reconstructed Python venv and actual LIFELINE source scope, not deployed site.
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
[ "${CI_COMMIT_REF_NAME:-}" = "qualification/hospitality-v4-ubuntu-python-install-20261216" ]
repo=$(pwd); out="$repo/python-security-evidence"; mkdir -p "$out"
work=$(mktemp -d /tmp/lifeline-python-security.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
[ -x "$repo/qualified-venv/bin/python" ]
mkdir -p "$work/target/etc" "$work/target/var/lib/dpkg" "$work/target/opt" "$work/clean-home" "$work/bin"
cp -L /etc/os-release "$work/target/etc/os-release"
cp /var/lib/dpkg/status "$work/target/var/lib/dpkg/status"
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/dpkg-inventory.tsv"
"$repo/qualified-venv/bin/python" -c 'import importlib.metadata,json; print(json.dumps(sorted([{"name":d.metadata["Name"],"version":d.version} for d in importlib.metadata.distributions()],key=lambda x:x["name"])))' > "$out/python-inventory.json"
# Snapshot exact installed library files, not wheels or lock-only substitutes.
cp -a "$repo/qualified-venv" "$work/target/opt/qualified-venv"
cp -a "$repo/lifeline_hospitality" "$work/target/opt/lifeline_hospitality"
# No Git metadata, site configuration, CI environment or customer files.
test ! -e "$work/target/opt/lifeline_hospitality/.git"
apt-get -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false update
apt-get -y --no-remove --no-install-recommends install skopeo umoci ca-certificates
fetch_binary() {
  local name="$1" image="$2" path="$3"
  skopeo --override-os linux --override-arch amd64 copy --preserve-digests "docker://$image" "oci:$work/$name:locked"
  # Docker schema-2 manifests cannot be unpacked directly by umoci. Verify the
  # original publisher manifest, then permit only a lossless local format change.
  local expected="${image##*@sha256:}" source="$work/$name"
  # Convert descriptors only. Skopeo's automatic conversion can rewrite the
  # config JSON. Preserve and verify the exact publisher config and layer bytes.
  python3.14 - "$source" "$expected" <<'PY'
import hashlib,json,pathlib,re,sys
root=pathlib.Path(sys.argv[1]);expected=sys.argv[2]
def checked_blob(digest,size):
    assert re.fullmatch(r'sha256:[0-9a-f]{64}',digest)
    p=root/'blobs'/'sha256'/digest[7:]
    assert p.stat().st_size==size
    with p.open('rb') as f: actual=hashlib.file_digest(f,'sha256').hexdigest()
    assert actual==digest[7:]
    return p
index=json.loads((root/'index.json').read_text())
matches=[x for x in index['manifests'] if x.get('annotations',{}).get('org.opencontainers.image.ref.name')=='locked']
assert len(matches)==1
d=matches[0]
assert d['digest']=='sha256:'+expected
raw=checked_blob(d['digest'],d['size']).read_bytes()
manifest=json.loads(raw)
assert manifest['schemaVersion']==2
config=manifest['config'];layers=manifest['layers']
checked_blob(config['digest'],config['size'])
for layer in layers: checked_blob(layer['digest'],layer['size'])
mtype=manifest.get('mediaType',d['mediaType'])
if mtype=='application/vnd.docker.distribution.manifest.v2+json':
    assert config['mediaType']=='application/vnd.docker.container.image.v1+json'
    config['mediaType']='application/vnd.oci.image.config.v1+json'
    for layer in layers:
        assert layer['mediaType']=='application/vnd.docker.image.rootfs.diff.tar.gzip'
        layer['mediaType']='application/vnd.oci.image.layer.v1.tar+gzip'
    manifest['mediaType']='application/vnd.oci.image.manifest.v1+json'
    converted=json.dumps(manifest,separators=(',',':')).encode()
    digest=hashlib.sha256(converted).hexdigest()
    (root/'blobs'/'sha256'/digest).write_bytes(converted)
    d.update(mediaType=manifest['mediaType'],digest='sha256:'+digest,size=len(converted))
    (root/'index.json').write_text(json.dumps(index,separators=(',',':')))
elif mtype!='application/vnd.oci.image.manifest.v1+json':
    raise ValueError('Unsupported publisher manifest type')
print('Verified original manifest, config and all layers; OCI descriptor normalization only.')
PY
  umoci unpack --image "$source:locked" "$work/$name-bundle"
  test -f "$work/$name-bundle/rootfs/$path"
  install -m 0755 "$work/$name-bundle/rootfs/$path" "$work/bin/$name"
  printf '%s\t%s\n' "$name" "$image" >> "$out/scanner-images.tsv"
  sha256sum "$work/bin/$name" >> "$out/scanner-binaries.sha256"
}
fetch_binary trivy 'docker.io/aquasec/trivy@sha256:2549d88efbca87517ad102cbd43e741624b5ecd04cb86fa17798774f5a80844c' 'usr/local/bin/trivy'
fetch_binary syft 'docker.io/anchore/syft@sha256:9c2563b5fb56e9f5e9cb5b6cf10b9ab0dc6a6d1c1b1e24165bcdf9c8c85a9584' 'syft'
fetch_binary grype 'docker.io/anchore/grype@sha256:f51a9094a94d5842328a89f11175dfbec7ca7cf148c7fdd0030d1747cff7df7f' 'grype'
cd "$work"
run_clean() { env -i HOME="$work/clean-home" PATH=/usr/bin:/bin SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt "$@"; }
run_clean "$work/bin/trivy" --version > "$out/trivy-version.txt"
run_clean "$work/bin/syft" version > "$out/syft-version.txt"
run_clean "$work/bin/grype" version > "$out/grype-version.txt"
run_clean "$work/bin/trivy" rootfs --scanners vuln,secret --pkg-types os,library --list-all-pkgs --ignorefile /dev/null --format json --output "$work/trivy-raw.json" "$work/target"
python3.14 "$repo/ci/redact_secret_evidence.py" "$work/trivy-raw.json" "$out/trivy.json"
run_clean "$work/bin/syft" scan "dir:$work/target" -o syft-json > "$out/syft.json"
run_clean "$work/bin/grype" "sbom:$out/syft.json" -o json > "$out/grype.json"
run_clean "$work/bin/grype" db status -o json > "$out/grype-db-status.json"
cd "$repo"
python3.14 ci/verify_python_security.py "$out"
