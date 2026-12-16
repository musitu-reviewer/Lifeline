"""Evaluate actual npm tar component coverage and severity without exclusions."""
import json,sys
from pathlib import Path
root=Path(sys.argv[1])
t=json.loads((root/"trivy.json").read_text());s=json.loads((root/"syft.json").read_text());g=json.loads((root/"grype.json").read_text())
assert isinstance(t.get("Results"),list) and t["Results"] and s.get("artifacts") and isinstance(g.get("matches"),list)
tv={(p["Name"],p["Version"]) for r in t["Results"] if r.get("Type") in {"node-pkg","npm","yarn","pnpm"} for p in r.get("Packages",[])}
sv={(p["name"],p["version"]) for p in s["artifacts"] if p["type"]=="npm"}
covered=("tar","7.5.24") in tv and ("tar","7.5.24") in sv and ("tar","7.5.22") not in tv and ("tar","7.5.22") not in sv
counts={"trivy":sum(v.get("PkgName")=="tar" and v.get("Severity","").upper() in {"HIGH","CRITICAL"} for r in t["Results"] for v in r.get("Vulnerabilities") or []),"grype":sum(m["artifact"].get("name")=="tar" and m["vulnerability"].get("severity","").upper() in {"HIGH","CRITICAL"} for m in g["matches"])}
ignored=len(g.get("ignoredMatches") or [])+sum(len(r.get("ModifiedFindings") or []) for r in t["Results"])
passed=covered and not any(counts.values()) and not ignored
report={"classification":"SCOPED_NPM_TAR_DUAL_SCANNER_COMPONENT","version":"7.5.24","actual_component_coverage":covered,"critical_high_counts":counts,"ignored_records":ignored,"component_pass":passed,"full_runtime_scan":"NOT_RUN","release_authorized":False}
(root/"report.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report));raise SystemExit(0 if passed else 1)
