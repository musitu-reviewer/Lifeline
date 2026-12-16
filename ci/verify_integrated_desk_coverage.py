"""Fail closed if either scanner inventory omits installed Bench or Node packages."""
import json,pathlib,re,sys
probe=json.loads(pathlib.Path(sys.argv[1]).read_text())
root=pathlib.Path(sys.argv[2])
assert probe["classification"]=="SCOPED_COMBINED_DESK_BENCH_RUNTIME" and probe["release_authorized"] is False
t=json.loads((root/"trivy.json").read_text())
s=json.loads((root/"syft.json").read_text())
def canon(name):return re.sub(r"[-_.]+","-",name).lower()
py={(canon(n),v) for n,v in probe["bench_python_inventory"]}
node={tuple(x) for x in probe["node_inventory"]}
assert py and node
tp={(canon(p["Name"]),p["Version"]) for r in t["Results"] if r.get("Type")=="python-pkg" for p in r.get("Packages",[])}
sp={(canon(p["name"]),p["version"]) for p in s["artifacts"] if p.get("type")=="python"}
tn={(p["Name"],p["Version"]) for r in t["Results"] if r.get("Type") in {"node-pkg","npm","yarn","pnpm"} for p in r.get("Packages",[])}
sn={(p["name"],p["version"]) for p in s["artifacts"] if p.get("type")=="npm"}
missing={"trivy_bench_python":sorted(py-tp),"syft_bench_python":sorted(py-sp),"trivy_node":sorted(node-tn),"syft_node":sorted(node-sn)}
print(json.dumps({"classification":"SCOPED_COMBINED_DESK_BENCH_SCANNER_COVERAGE","expected_bench_python":len(py),"expected_node":len(node),"missing":missing,"coverage_pass":not any(missing.values()),"release_authorized":False},indent=2))
raise SystemExit(1 if any(missing.values()) else 0)
