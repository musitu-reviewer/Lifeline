#!/bin/bash
# Actual build-to-runtime transition in disposable CI, not a scanner exclusion.
set -euo pipefail
umask 077
[ "${CI:-}" = true ] && [ "${CI_PROJECT_ID:-}" = 90373863 ]
[ "${CI_COMMIT_REF_NAME:-}" = "qualification/hospitality-v4-ubuntu-python-install-20261216" ]
[ "$(id -u)" = 0 ] && [ -s /tmp/lifeline-base-packages.tsv ]
repo=$(pwd); out="$repo/runtime-preparation-evidence"; mkdir -p "$out"
py="$repo/qualified-venv/bin/python"
test -x "$py"
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/before-build-environment.tsv"
"$py" -c 'import importlib.metadata,json;print(json.dumps(sorted((d.metadata["Name"],d.version) for d in importlib.metadata.distributions())))' > "$out/python-before.json"
# Explicit runtime package contract. All base packages remain protected.
runtime=(python3.14 python3.14-venv python3-packaging libmysqlclient24 ca-certificates util-linux nodejs)
mapfile -t base < <(cut -f1 /tmp/lifeline-base-packages.tsv | sort -u)
mapfile -t installed < <(dpkg-query -W -f='${binary:Package}\t${db:Status-Status}\n' | awk -F '\t' '$2=="installed"{print $1}' | sort -u)
mapfile -t new < <(comm -13 <(printf '%s\n' "${base[@]}") <(printf '%s\n' "${installed[@]}"))
test "${#new[@]}" -gt 0
apt-mark manual "${base[@]}" > "$out/protected-base.txt"
apt-mark auto "${new[@]}" > "$out/new-build-auto.txt"
apt-mark manual "${runtime[@]}" > "$out/retained-runtime.txt"
apt-get -s autoremove --purge > "$out/removal-plan.txt"
python3.14 - "$out" /tmp/lifeline-base-packages.tsv <<'PY'
import pathlib,sys
out=pathlib.Path(sys.argv[1])
base={l.split("\t")[0].split(":")[0] for l in pathlib.Path(sys.argv[2]).read_text().splitlines()}
runtime={"python3.14","python3.14-venv","python3-packaging","libmysqlclient24","ca-certificates","util-linux","nodejs"}
removing={line.split()[1].split(":")[0] for line in (out/"removal-plan.txt").read_text().splitlines() if line.startswith(("Remv ","Purg "))}
if removing & (base|runtime):raise ValueError("Removal would change protected base or runtime packages")
if not {"linux-libc-dev","npm"}.issubset(removing):raise ValueError("Build-only packages not fully separated")
print("Approved runtime-only physical removal plan; base and declared runtime preserved.")
PY
apt-get -y autoremove --purge > "$out/removal-execution.txt"
apt-get check
for package in linux-libc-dev npm default-libmysqlclient-dev; do
  if dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null | grep -qx installed; then echo "Unexpected build package: $package";exit 1;fi
done
"$py" -m pip check | tee "$out/pip-check.txt"
"$py" -c 'import MySQLdb,docopt,googlemaps,plaid,pyqrcode,rauth,gunicorn,pypika,frappe,erpnext;print("Runtime imports PASS")' | tee "$out/imports.txt"
"$py" -c 'import importlib.metadata,json;print(json.dumps(sorted((d.metadata["Name"],d.version) for d in importlib.metadata.distributions())))' > "$out/python-after.json"
cmp "$out/python-before.json" "$out/python-after.json"
# Verify linked shared objects across installed native extension files.
"$py" - "$out" <<'PY'
import pathlib,sys,subprocess,json
out=pathlib.Path(sys.argv[1]);root=pathlib.Path(sys.prefix)
rows=[];missing=[]
for p in sorted(root.rglob("*")):
    if not p.is_file() or p.is_symlink() or ".so" not in p.name:continue
    with p.open("rb") as f:
        if f.read(4)!=b"\x7fELF":continue
    result=subprocess.run(["ldd",str(p)],capture_output=True,text=True,timeout=20)
    lines=[x.strip() for x in result.stdout.splitlines() if "not found" in x]
    rows.append({"path":str(p.relative_to(root)),"exit":result.returncode,"missing":lines})
    if lines:missing.append(rows[-1])
(out/"native-linkage.json").write_text(json.dumps(rows,indent=2))
print(json.dumps({"native_objects":len(rows),"missing_linkage":missing[:30],"release_authorized":False},indent=2))
if missing:raise SystemExit("Runtime linkage incomplete")
PY
dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${db:Status-Status}\n' > "$out/actual-runtime.tsv"
printf '%s\n' '{"classification":"PHYSICAL_BUILD_RUNTIME_SEPARATION","historical_python_inventory":"UNCHANGED","production_site":"NOT_RUN","release_authorized":false}' | tee "$out/report.json"
