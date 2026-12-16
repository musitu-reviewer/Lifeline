"""Check real image scanner evidence for the actual publisher npm/tar candidate."""
import json,sys
from pathlib import Path
root=Path(sys.argv[1])
candidate=json.loads((root/"replacement.json").read_text())
version=candidate["tar"]
t=json.loads((root/"trivy.json").read_text());s=json.loads((root/"syft.json").read_text());g=json.loads((root/"grype.json").read_text())
assert isinstance(t.get("Results"),list) and t["Results"] and s.get("artifacts") and isinstance(g.get("matches"),list)
tv={(p["Name"],p["Version"]) for r in t["Results"] if r.get("Type") in {"node-pkg","npm","yarn","pnpm"} for p in r.get("Packages",[])}
sv={(p["name"],p["version"]) for p in s["artifacts"] if p["type"]=="npm"}
covered=all(("tar",version) in x and ("npm",candidate["npm"]) in x and ("tar","7.5.22") not in x and ("tar","7.5.24") not in x for x in (tv,sv))
counts={"trivy":sum(v.get("Severity","").upper() in {"HIGH","CRITICAL"} for r in t["Results"] if r.get("Type") in {"node-pkg","npm","yarn","pnpm"} for v in r.get("Vulnerabilities") or []),"grype":sum(m["artifact"].get("type")=="npm" and m["vulnerability"].get("severity","").upper() in {"HIGH","CRITICAL"} for m in g["matches"])}
ignored=len(g.get("ignoredMatches") or [])+sum(len(r.get("ModifiedFindings") or []) for r in t["Results"])
passed=covered and not any(counts.values()) and not ignored
report={"classification":"SCOPED_OFFICIAL_NPM_RELEASE_DUAL_SCANNER_COMPONENT","npm":candidate["npm"],"tar":version,"actual_component_coverage":covered,"all_node_package_critical_high_counts":counts,"ignored_records":ignored,"component_pass":passed,"full_runtime_scan":"NOT_RUN","release_authorized":False}
(root/"report.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report));raise SystemExit(0 if passed else 1)
