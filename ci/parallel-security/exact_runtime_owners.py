"""Read preserved full-image scanner and package inventory, not a release gate."""
import json,pathlib,sys,collections
sys.path.insert(0,"ci")
from collect_release_dossier import inventory
root=pathlib.Path(sys.argv[1]);inventory(root)
p=root/"runtime-image"
t,s,g=[json.loads((p/n).read_text()) for n in ("trivy.json","syft.json","grype.json")]
dpkg=[line.split("\t") for line in (p/"dpkg.tsv").read_text().splitlines()]
def selected(n):return n.lower() in {"setuptools","pdfkit","pebble"}
trivy=[{"target":row.get("Target"),"package":v["PkgName"],"installed":v.get("InstalledVersion"),"fixed":v.get("FixedVersion"),"severity":v.get("Severity")} for row in t["Results"] for v in row.get("Vulnerabilities") or [] if selected(v["PkgName"]) and v.get("Severity","").upper() in {"HIGH","CRITICAL"}]
grype=[{"package":m["artifact"]["name"],"version":m["artifact"]["version"],"paths":[x.get("path") for x in m["artifact"].get("locations",[])],"fixed":m["vulnerability"].get("fix",{}).get("versions"),"severity":m["vulnerability"]["severity"]} for m in g["matches"] if selected(m["artifact"]["name"]) and m["vulnerability"]["severity"].upper() in {"HIGH","CRITICAL"}]
go=[{"name":a["name"],"version":a["version"],"type":a["type"],"paths":[x.get("path") for x in a.get("locations",[])],"metadata":{k:v for k,v in (a.get("metadata") or {}).items() if k in {"goCompiledVersion","goBuildSettings","mainModule","mainModuleVersion","moduleName","moduleVersion"}}} for a in s["artifacts"] if any("/usr/bin/pebble"==x.get("path") for x in a.get("locations",[]))]
report={"classification":"EXACT_COMBINED_RUNTIME_RESIDUAL_OWNER_REVIEW","source_image":(p/"image-id.txt").read_text().strip(),"dpkg_pebble":[x for x in dpkg if x[0].split(":")[0]=="pebble"],"trivy_python":trivy,"grype_python":grype,"pebble_artifacts":go,"release_authorized":False}
pathlib.Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
