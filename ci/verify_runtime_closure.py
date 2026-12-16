"""Additional scoped binary/library scan evidence; not full application closure."""
import json, pathlib, sys
out=pathlib.Path(sys.argv[1])
def load(n):return json.loads((out/n).read_text())
t,s,g=load("trivy-p0.json"),load("syft-p0.json"),load("grype-p0.json")
binary_results=[x for x in t.get("Results",[]) if x.get("Type")=="gobinary" and str(x.get("Target","")).endswith("restic")]
syft_go=[x for x in s.get("artifacts",[]) if x.get("type")=="go-module"]
trivy_packages=[p for x in binary_results for p in x.get("Packages",[])]
trivy_covered=any(str(x.get("Name","")).lower() in {"stdlib","go","go-stdlib"} for x in trivy_packages)
syft_covered=any(str(x.get("name","")).lower() in {"stdlib","go","go-stdlib"} for x in syft_go)
def count(rows,key):
    return {n:sum(str(key(x)).lower()==n for x in rows) for n in ("critical","high")}
tv=[v for x in t.get("Results",[]) for v in x.get("Vulnerabilities",[])]
gv=g.get("matches",[])
a,b=count(tv,lambda x:x.get("Severity","")),count(gv,lambda x:x.get("vulnerability",{}).get("severity",""))
ignored=len(g.get("ignoredMatches") or [])+sum(len(x.get("ModifiedFindings") or []) for x in t.get("Results",[]))
coverage=bool(trivy_covered and syft_covered)
ok=coverage and ignored==0 and all(x["critical"]==0 and x["high"]<=47 for x in (a,b))
report={"classification":"SCOPED_UBUNTU_OS_AND_RESTIC_BINARY_SCAN","trivy_go_stdlib_covered":trivy_covered,"syft_go_stdlib_covered":syft_covered,"trivy_go_package_count":len(trivy_packages),"syft_go_package_count":len(syft_go),"severe_counts":{"trivy":a,"grype":b},"ignored_records":ignored,"scope_pass":ok,"full_application_scan":"NOT_RUN","release_authorized":False}
(out/"runtime-closure.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
raise SystemExit(0 if ok else 1)
