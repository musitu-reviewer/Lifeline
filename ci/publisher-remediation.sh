#!/bin/bash
# Compare only the immutable public publisher baseline and signed APT derivative.
# Do not publish images, use live credentials, or claim full product acceptance.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = musitu-reviewer/Lifeline
test "$GITHUB_REPOSITORY_ID" = 1498891738
test "$GITHUB_REF" = refs/heads/integration/hospitality-v4-github-20261216
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
base='docker.io/frappe/erpnext@sha256:de6a89a1f2ea3fd5268ecdccda8ce8d42880abba1545238726dbc055f9c3df41'
trivy='docker.io/aquasec/trivy@sha256:2549d88efbca87517ad102cbd43e741624b5ecd04cb86fa17798774f5a80844c'
syft='docker.io/anchore/syft@sha256:9c2563b5fb56e9f5e9cb5b6cf10b9ab0dc6a6d1c1b1e24165bcdf9c8c85a9584'
grype='docker.io/anchore/grype@sha256:f51a9094a94d5842328a89f11175dfbec7ca7cf148c7fdd0030d1747cff7df7f'
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
out="$PWD/publisher-remediation-evidence"
mkdir -p "$out" "$work/input" "$work/trivy" "$work/grype" "$work/scanner-tmp"
printf 'repository=%s\ncommit=%s\nrun=%s\nattempt=%s\nscope=PUBLIC_PUBLISHER_DERIVATIVE_ONLY\nrelease_authorized=false\n' "$GITHUB_REPOSITORY" "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" > "$out/identity.txt"
docker pull --platform linux/amd64 "$base"
docker tag "$base" lifeline-publisher-baseline:qualification
user=$(docker image inspect --format '{{.Config.User}}' "$base")
case "$user" in ''|root|0|root:*|0:*) echo "Non-root publisher user required"; exit 1;; esac
docker image inspect "$base" > "$work/baseline-inspect.json"
docker build --platform linux/amd64 --pull=false --no-cache --build-arg "ORIGINAL_USER=$user" -f ci/Dockerfile.publisher-remediation -t lifeline-publisher-candidate:qualification .
docker image inspect lifeline-publisher-candidate:qualification > "$work/candidate-inspect.json"
python3 - "$work" "$out" <<'PY'
import json,pathlib,sys
work,out=map(pathlib.Path,sys.argv[1:])
a,b=[json.loads((work/(x+'-inspect.json')).read_text())[0] for x in ('baseline','candidate')]
keys=('User','Env','Entrypoint','Cmd','WorkingDir','ExposedPorts','Volumes','Healthcheck','StopSignal')
assert all(a['Config'].get(k)==b['Config'].get(k) for k in keys), 'Publisher runtime configuration changed'
assert a['Os']==b['Os']=='linux' and a['Architecture']==b['Architecture']=='amd64'
assert a['RootFS']['Layers']==b['RootFS']['Layers'][:len(a['RootFS']['Layers'])]
assert a['Id']!=b['Id'], 'Candidate image must have independent identity'
r={'classification':'PUBLISHER_DERIVATIVE_IMAGE_IDENTITY_ONLY','baseline_config_digest':a['Id'],'candidate_config_digest':b['Id'],'baseline_layer_diff_ids':a['RootFS']['Layers'],'candidate_layer_diff_ids':b['RootFS']['Layers'],'runtime_configuration_preserved':True,'registry_publish':False,'release_authorized':False}
(out/'image-identity.json').write_text(json.dumps(r,indent=2)+'\n')
PY
docker pull --platform linux/amd64 "$trivy"
docker pull --platform linux/amd64 "$syft"
docker pull --platform linux/amd64 "$grype"
printf '%s\n' "$trivy" "$syft" "$grype" > "$out/scanner-images.txt"
# Only archive mounts; never mount the Docker socket or runner credentials.
scanner=(docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges -v "$work/scanner-tmp:/tmp:rw" -e HOME=/tmp -e TMPDIR=/tmp)
for kind in baseline candidate; do
  image="lifeline-publisher-$kind:qualification"
  d="$out/$kind"; mkdir "$d"
  docker run --rm --network none --entrypoint /bin/sh "$image" -ec 'dpkg-query -W -f='"'"'${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n'"'"'' > "$d/dpkg.tsv"
  rc=0
  docker run --rm --network none --entrypoint /bin/sh "$image" -ec '
    cd /home/frappe/frappe-bench
    env/bin/python -c "import frappe, erpnext; print(\"Native package imports succeeded\")"
    env/bin/python -m pip check
    found=
    for d in /home/frappe/.nvm/versions/node/*/bin /usr/local/bin /usr/bin; do
      if [ -x "$d/node" ] && [ -x "$d/yarn" ]; then found="$d"; break; fi
    done
    test -n "$found"
    "$found/node" --version
    PATH="$found:$PATH" "$found/yarn" --version
  ' > "$d/runtime.log" 2>&1 || rc=$?
  printf '%s\n' "$rc" > "$d/runtime-exit.txt"
  docker save -o "$work/input/image.tar" "$image"
  sha256sum "$work/input/image.tar" | cut -d ' ' -f 1 > "$d/archive-sha256.txt"
  skip=(); auto=true
  if [ "$kind" = candidate ]; then skip=(--skip-db-update); auto=false; fi
  "${scanner[@]}" -v "$work/input:/input:ro" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache image --input /input/image.tar --scanners vuln --list-all-pkgs --ignorefile /dev/null "${skip[@]}" --format json > "$d/trivy.json"
  "${scanner[@]}" -v "$work/input:/input:ro" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache --version > "$d/trivy-version.txt"
  "${scanner[@]}" -v "$work/input:/input:ro" "$syft" scan docker-archive:/input/image.tar -o syft-json > "$d/syft.json"
  "${scanner[@]}" -v "$d:/reports:ro" -v "$work/grype:/cache" -e GRYPE_DB_CACHE_DIR=/cache -e GRYPE_DB_AUTO_UPDATE="$auto" "$grype" sbom:/reports/syft.json -o json > "$d/grype.json"
  "${scanner[@]}" -v "$work/grype:/cache" -e GRYPE_DB_CACHE_DIR=/cache -e GRYPE_DB_AUTO_UPDATE=false "$grype" db status -o json > "$d/grype-db.json"
  # Never upload raw secret matches, even for the public publisher image.
  "${scanner[@]}" -v "$work/input:/input:ro" -v "$work/trivy:/cache" "$trivy" --cache-dir /cache image --input /input/image.tar --scanners secret --ignorefile /dev/null --format json > "$work/secret.json"
  python3 - "$work/secret.json" "$d/secret-count.json" <<'PY'
import json,pathlib,sys
r=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert isinstance(r.get('Results'),list) and r['Results'], 'Secret scan must identify targets'
assert all(isinstance(x,dict) for x in r['Results'])
n=sum(len(x.get('Secrets') or []) for x in r['Results'])
pathlib.Path(sys.argv[2]).write_text(json.dumps({'detected':n,'raw_matches_preserved_publicly':False})+'\n')
PY
  rm -f "$work/input/image.tar" "$work/secret.json"
done
python3 - "$out" <<'PY'
import json,pathlib,sys
out=pathlib.Path(sys.argv[1])
def load(p): return json.loads(p.read_text())
def inv(d):
    return {x[0]:x[1] for line in (d/'dpkg.tsv').read_text().splitlines() if (x:=line.split('\t'))[3]=='installed'}
def scan(d):
    t=load(d/'trivy.json'); s=load(d/'syft.json'); g=load(d/'grype.json')
    assert isinstance(t.get('Results'),list) and t['Results']
    assert isinstance(g.get('matches'),list) and s.get('artifacts')
    assert not g.get('ignoredMatches') and not any(x.get('ModifiedFindings') for x in t['Results'])
    packages=inv(d)
    trivy_pkgs={p['Name'].split(':')[0] for x in t['Results'] if x.get('Class')=='os-pkgs' for p in x.get('Packages',[])}
    syft_pkgs={p['name'].split(':')[0] for p in s['artifacts'] if p.get('type')=='deb'}
    assert packages and all(p.split(':')[0] in trivy_pkgs and p.split(':')[0] in syft_pkgs for p in packages), 'OS package coverage missing'
    tf=[(v['VulnerabilityID'],v['PkgName'],v.get('Severity','').upper()) for x in t['Results'] for v in x.get('Vulnerabilities') or []]
    gf=[(m['vulnerability']['id'],m['artifact']['name'],m['vulnerability'].get('severity','').upper()) for m in g['matches']]
    counts=lambda rows:{sev.lower():sum(row[2]==sev for row in rows) for sev in ('CRITICAL','HIGH')}
    return {'trivy':counts(tf),'grype':counts(gf),'secrets':load(d/'secret-count.json')['detected'],'runtime_exit':int((d/'runtime-exit.txt').read_text()),'installed_os_packages':len(packages),'sbom_packages':len(s['artifacts'])}
a,b=out/'baseline',out/'candidate'
before,after=inv(a),inv(b)
removed=sorted(set(before)-set(after))
changes={k:{'before':before[k],'after':after[k]} for k in sorted(before.keys()&after.keys()) if before[k]!=after[k]}
db_same=(a/'trivy-version.txt').read_bytes()==(b/'trivy-version.txt').read_bytes() and load(a/'grype-db.json')==load(b/'grype-db.json')
r={'classification':'SCOPED_PUBLISHER_DERIVATIVE_COMPARISON_ONLY','baseline':scan(a),'candidate':scan(b),'same_reported_scanner_db':db_same,'removed_packages':removed,'changed_packages':changes,'full_lifeline_runtime':False,'native_financial':'NOT_RUN','native_browser':'NOT_RUN','release_authorized':False}
(out/'comparison.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({k:r[k] for k in ('classification','baseline','candidate','same_reported_scanner_db','release_authorized')},indent=2))
assert not removed and db_same and r['baseline']['runtime_exit']==r['candidate']['runtime_exit']==0
assert r['candidate']['secrets']==0
PY
