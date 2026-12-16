"""Fail closed on actual installed OS/Python coverage and complete severe counts."""
import json,pathlib,sys
from packaging.utils import canonicalize_name
from packaging.version import Version
out=pathlib.Path(sys.argv[1])
def load(n):return json.loads((out/n).read_text())
def pair(n,v):
    try:return (canonicalize_name(n),str(Version(v)))
    except Exception:return (canonicalize_name(n),v)
def deb_version(p):
    v=p["Version"];release=p.get("Release") or "";epoch=p.get("Epoch") or 0
    if release and not v.endswith("-"+release):v+="-"+release
    if epoch and ":" not in v:v=f"{epoch}:{v}"
    return v
os_installed=set()
for line in (out/"dpkg-inventory.tsv").read_text().splitlines():
    name,version,source,status=line.split("\t")
    if status=="installed":os_installed.add((name.split(":",1)[0],version))
python_installed={pair(x["name"],x["version"]) for x in load("python-inventory.json")}
if len(python_installed)<226 or not os_installed:raise ValueError("Incomplete candidate inventory")
t,s,g=load("trivy.json"),load("syft.json"),load("grype.json")
tv_os=set();tv_py=set();trivy_v=[];secrets=[];ignored=0
for result in t.get("Results",[]):
    cls=result.get("Class");typ=result.get("Type","")
    for p in result.get("Packages",[]):
        if cls=="os-pkgs":tv_os.add((p["Name"].split(":",1)[0],deb_version(p)))
        elif typ in {"python-pkg","pip","pipenv","poetry","uv"} or cls=="lang-pkgs" and "python" in typ:tv_py.add(pair(p["Name"],p["Version"]))
    trivy_v.extend(result.get("Vulnerabilities") or [])
    for secret in result.get("Secrets") or []:
        # Do not print the matched secret. Preserve target and rule only.
        secrets.append({"target":result.get("Target"),"rule":secret.get("RuleID"),"severity":secret.get("Severity")})
    ignored+=len(result.get("ModifiedFindings") or [])
sy_os={(a["name"].split(":",1)[0],a["version"]) for a in s.get("artifacts",[]) if a.get("type")=="deb"}
sy_py={pair(a["name"],a["version"]) for a in s.get("artifacts",[]) if a.get("type")=="python"}
if not isinstance(g.get("matches"),list):raise ValueError("Missing independent matches")
ignored+=len(g.get("ignoredMatches") or [])
def findings(rows):
    return [r for r in rows if str(r.get("severity","")).lower() in {"critical","high"}]
a=findings([{"id":v["VulnerabilityID"],"package":v["PkgName"],"version":v["InstalledVersion"],"severity":v["Severity"],"fixed":v.get("FixedVersion")} for v in trivy_v])
b=findings([{"id":m["vulnerability"]["id"],"package":m["artifact"]["name"],"version":m["artifact"]["version"],"severity":m["vulnerability"]["severity"],"fixed":m["vulnerability"].get("fix",{}).get("versions",[])} for m in g["matches"]])
missing={"trivy_os":sorted(os_installed-tv_os),"syft_os":sorted(os_installed-sy_os),"trivy_python":sorted(python_installed-tv_py),"syft_python":sorted(python_installed-sy_py)}
def counts(rows):return {n:sum(r["severity"].lower()==n for r in rows) for n in ("critical","high")}
severe={"trivy":counts(a),"grype":counts(b)}
ok=not any(missing.values()) and ignored==0 and not secrets and all(x["critical"]==0 and x["high"]<=47 for x in severe.values())
report={"classification":"SCOPED_RECONSTRUCTED_PYTHON_AND_OS_SECURITY","installed":{"os":len(os_installed),"python":len(python_installed)},"missing":missing,"severe_counts":severe,"secret_findings":len(secrets),"ignored_records":ignored,"scope_pass":ok,"native_site":"NOT_RUN","node_asset_closure":"NOT_RUN","release_authorized":False}
(out/"report.json").write_text(json.dumps(report,indent=2))
(out/"severe-findings.json").write_text(json.dumps({"trivy":a,"grype":b},indent=2))
(out/"secret-rules.json").write_text(json.dumps(secrets,indent=2))
print(json.dumps(report,indent=2))
# Emit only bounded vulnerability metadata, never exploit details or matched secret text.
from collections import Counter
groups={}
for label,rows in (("trivy",a),("grype",b)):
    groups[label]=[{"package":p,"version":ver,"severity":sev,"count":n} for (p,ver,sev),n in sorted(Counter((r["package"],r["version"],r["severity"]) for r in rows).items())]
(out/"severe-package-groups.json").write_text(json.dumps(groups,indent=2))
print(json.dumps({"severe_package_groups":groups},indent=2))
# Keep the original fail-closed policy. Summarize scanner-owned status reasons
# separately so that ignored/modified findings can be reviewed, not waived.
modified=Counter(str(x.get("Status",x.get("status","UNKNOWN"))) for r in t.get("Results",[]) for x in (r.get("ModifiedFindings") or []))
ignored_types=Counter(str(x.get("appliedIgnoreRules",[{}])[0].get("reason","UNSPECIFIED"))[:120] if isinstance(x.get("appliedIgnoreRules"),list) and x["appliedIgnoreRules"] and isinstance(x["appliedIgnoreRules"][0],dict) else "UNSPECIFIED" for x in (g.get("ignoredMatches") or []))
print(json.dumps({"scanner_modified_statuses":dict(modified),"scanner_ignored_reasons":dict(ignored_types)},indent=2))
print(json.dumps({"severe_packages":{"trivy":sorted(set(x["package"] for x in a)),"grype":sorted(set(x["package"] for x in b))}},indent=2))
raise SystemExit(0 if ok else 1)
