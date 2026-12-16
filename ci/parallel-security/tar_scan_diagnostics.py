"""Inspect preserved scanner records without admitting suppressed evidence."""
import json,pathlib,sys
sys.path.insert(0,"ci")
from collect_release_dossier import inventory
root=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
bound=inventory(root)
report={}
for scope in ("baseline","candidate"):
    def load(name):
        path=scope+"/"+name
        if path not in bound:raise ValueError("Unbound scanner record")
        return json.loads((root/path).read_text())
    t,s,g=map(load,("trivy.json","syft.json","grype.json"))
    def tar_trivy(v):return v.get("PkgName")=="tar" and v.get("Severity","").upper() in ("HIGH","CRITICAL")
    def tar_grype(v):return v.get("artifact",{}).get("name")=="tar" and v.get("vulnerability",{}).get("severity","").upper() in ("HIGH","CRITICAL")
    modified=[v for x in t["Results"] for v in x.get("ModifiedFindings") or []]
    ignored=g.get("ignoredMatches") or []
    def label(row):
        return {"package":row.get("artifact",{}).get("name"),"type":row.get("artifact",{}).get("type"),"severity":row.get("vulnerability",{}).get("severity"),"rule_fields":sorted(str(k) for rule in row.get("appliedIgnoreRules") or [] if isinstance(rule,dict) for k in rule)}
    report[scope]={"trivy_active_tar_severe":sum(tar_trivy(v) for x in t["Results"] for v in x.get("Vulnerabilities") or []),"grype_active_tar_severe":sum(tar_grype(v) for v in g["matches"]),"trivy_modified_count":len(modified),"trivy_modified_tar_count":sum(v.get("PkgName")=="tar" for v in modified),"grype_ignored_count":len(ignored),"grype_ignored_tar_severe":sum(tar_grype(v) for v in ignored),"grype_ignored_owners":[label(x) for x in ignored],"tar_inventory":[{"name":a["name"],"version":a["version"],"type":a["type"]} for a in s["artifacts"] if a["name"]=="tar" and a["type"]=="npm"]}
result={"classification":"PRESERVED_TAR_SCANNER_SUPPRESSION_DIAGNOSTIC_ONLY","source_run":49888837639,"source_artifact":17043185079,"scopes":report,"strict_admission":"NOT_GRANTED","release_authorized":False}
out.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result))
