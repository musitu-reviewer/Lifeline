"""Review remaining fixed-version constraints from exact archived reports; no admission."""
import collections,json,pathlib,sys
sys.path.insert(0,"ci")
from collect_release_dossier import inventory
tar_root,combined,out=map(pathlib.Path,sys.argv[1:])
inventory(tar_root);inventory(combined)
def load(p):return json.loads(p.read_text())
t=load(tar_root/"candidate/trivy.json")
g=load(tar_root/"candidate/grype.json")
s=load(combined/"runtime-image/syft.json")
def severe(v):return v.upper() in ("HIGH","CRITICAL")
fixed_t=collections.Counter(v.get("FixedVersion","") for row in t["Results"] for v in row.get("Vulnerabilities") or [] if v["PkgName"]=="tar" and severe(v["Severity"]))
fixed_g=collections.Counter(", ".join(m["vulnerability"].get("fix",{}).get("versions") or []) for m in g["matches"] if m["artifact"]["name"]=="tar" and severe(m["vulnerability"]["severity"]))
owners=[{"name":a["name"],"version":a["version"],"type":a["type"],"paths":[x.get("path") for x in a.get("locations",[]) if str(x.get("path","")).startswith(("/work/","/usr/","/opt/"))]} for a in s["artifacts"] if a["name"].lower() in {"setuptools","pdfkit","pebble"}]
r={"classification":"RESIDUAL_PATCH_CONSTRAINTS_ONLY","tar_candidate":"7.5.24","trivy_fixed_version_counts":dict(fixed_t),"grype_fixed_version_counts":dict(fixed_g),"python_and_go_owners":owners,"release_authorized":False}
out.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
