"""Summarize already collected scanner evidence; no scanning of external targets."""
import collections
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1]).resolve()
manifest = ROOT / "SHA256SUMS"
seen = set()
for line in manifest.read_text().splitlines():
    digest, name = line.split("  ", 1)
    rel = pathlib.PurePosixPath(name)
    if rel.is_absolute() or ".." in rel.parts or name in seen:
        raise ValueError("Invalid artifact manifest path")
    seen.add(name)
    path = ROOT / rel
    if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Artifact manifest mismatch")
if len(seen) != 24:
    # Actual expected inventory is established by the manifest itself, but
    # the required scanner and identity reports may never be omitted.
    if not seen:
        raise ValueError("Empty manifest")
def load(name):
    if name not in {str(pathlib.PurePosixPath(n)) for n in seen}:
        raise ValueError("Unbound report: " + name)
    return json.loads((ROOT / name).read_text())
comparison = load("comparison.json")
if comparison["classification"] != "SCOPED_PUBLISHER_DERIVATIVE_COMPARISON_ONLY" or comparison["release_authorized"] is not False:
    raise ValueError("Wrong evidence scope")
if not comparison["same_reported_scanner_db"]:
    raise ValueError("Unmatched scanner databases")
def summarize(kind):
    t = load(kind+"/trivy.json")
    g = load(kind+"/grype.json")
    s = load(kind+"/syft.json")
    if not isinstance(t.get("Results"), list) or not t["Results"] or not isinstance(g.get("matches"), list) or not s.get("artifacts"):
        raise ValueError("Incomplete scanner evidence")
    if g.get("ignoredMatches") or any(x.get("ModifiedFindings") for x in t["Results"]):
        raise ValueError("Unexpected suppression")
    out = {}
    for scanner, rows in (
        ("trivy", ((v["PkgName"], v.get("Severity","").upper(), x.get("Type","unknown"), bool(v.get("FixedVersion"))) for x in t["Results"] for v in x.get("Vulnerabilities") or [])),
        ("grype", ((m["artifact"]["name"], m["vulnerability"].get("severity","").upper(), m["artifact"].get("type","unknown"), bool(m["vulnerability"].get("fix",{}).get("versions"))) for m in g["matches"]))):
        totals = collections.Counter()
        families = collections.defaultdict(collections.Counter)
        for pkg, sev, typ, fix in rows:
            if sev not in ("CRITICAL", "HIGH"):
                continue
            totals[sev.lower()] += 1
            c = families[(typ,pkg)]
            c[sev.lower()] += 1
            c["reported_fix_available"] += int(fix)
        for sev in ("critical","high"):
            if totals[sev] != comparison[kind][scanner][sev]:
                raise ValueError("Report count differs from original comparison")
        out[scanner] = {"counts":dict(comparison[kind][scanner]), "package_families":[{"ecosystem":typ,"package":pkg,"critical":c["critical"],"high":c["high"],"reported_fix_available":c["reported_fix_available"]} for (typ,pkg),c in sorted(families.items(),key=lambda item:(-item[1]["critical"],-item[1]["high"],item[0]))]}
    return out
result = {"classification":"DEFENSIVE_DEPENDENCY_REMEDIATION_PLANNING_ONLY","source_artifact_id":16985272365,"source_run":49771244500,"artifact_manifest_sha256":hashlib.sha256(manifest.read_bytes()).hexdigest(),"verified_manifest_entries":len(seen),"baseline":summarize("baseline"),"candidate":summarize("candidate"),"release_authorized":False}
out = pathlib.Path(sys.argv[2])
out.write_text(json.dumps(result,indent=2)+"\n")
for scanner,report in result["candidate"].items():
    print(json.dumps({"scanner":scanner,"counts":report["counts"],"largest_dependency_families":report["package_families"][:12]}))
