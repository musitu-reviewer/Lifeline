"""Strict scoped image verification: no release claims or ignored findings."""
import json,pathlib,re,sys
from verify_p0_scan import trivy_debian_version
from phase1_risk import evaluate
def canon(n):return re.sub(r"[-_.]+","-",n).lower()
def main(out):
    def load(name):return json.loads((out/name).read_text())
    t,s,g=load("trivy.json"),load("syft.json"),load("grype.json")
    assert isinstance(t.get("Results"),list) and t["Results"] and s.get("artifacts") and isinstance(g.get("matches"),list)
    assert t.get("Metadata",{}).get("OS",{}).get("Family")=="ubuntu" and str(t["Metadata"]["OS"].get("Name"))=="26.04"
    assert s.get("distro",{}).get("id")=="ubuntu" and str(s["distro"].get("versionID"))=="26.04"
    os_expected={(r[0].split(":")[0],r[1]) for line in (out/"dpkg.tsv").read_text().splitlines() if (r:=line.split("\t"))[2]=="installed"}
    py_expected={(canon(k),v) for k,v in load("python-inventory.json").items()}
    assert os_expected and len(py_expected)>=226 and any(n=="lifeline-hospitality" for n,v in py_expected)
    t_os={(p["Name"].split(":")[0],trivy_debian_version(p)) for x in t["Results"] if x.get("Class")=="os-pkgs" for p in x.get("Packages",[])}
    s_os={(p["name"].split(":")[0],p["version"]) for p in s["artifacts"] if p.get("type")=="deb"}
    t_py={(canon(p["Name"]),p["Version"]) for x in t["Results"] if x.get("Type")=="python-pkg" for p in x.get("Packages",[])}
    s_py={(canon(p["name"]),p["version"]) for p in s["artifacts"] if p.get("type")=="python"}
    missing={"trivy_os":sorted(os_expected-t_os),"syft_os":sorted(os_expected-s_os),"trivy_python":sorted(py_expected-t_py),"syft_python":sorted(py_expected-s_py)}
    ignored=len(g.get("ignoredMatches") or [])+sum(len(x.get("ModifiedFindings") or []) for x in t["Results"])
    tv=[v.get("Severity","").upper() for x in t["Results"] for v in x.get("Vulnerabilities") or []]
    gv=[m["vulnerability"].get("severity","").upper() for m in g["matches"]]
    def counts(rows):return {"critical":rows.count("CRITICAL"),"high":rows.count("HIGH")}
    severe={"trivy":counts(tv),"grype":counts(gv)}
    secrets=load("secret-count.json")["detected"]
    assert type(secrets) is int and secrets>=0
    runtime=int((out/"runtime-exit.txt").read_text())
    baseline=not any(missing.values()) and not ignored and not secrets and runtime==0
    ok=baseline and all(x["critical"]==0 and x["high"]==0 for x in severe.values())
    proof=load("shadow-package-proof.json") if (out/"shadow-package-proof.json").is_file() else None
    risk=evaluate(t,s,g,(out/"dpkg.tsv").read_text(),proof,(out/"image-id.txt").read_text().strip())
    phase1_ok=baseline and risk["accepted"] is True
    report={"classification":"SCOPED_UBUNTU_PYTHON_SERVICE_IMAGE_SCAN","os_packages":len(os_expected),"python_distributions":len(py_expected),"missing_coverage":missing,"severe_counts":severe,"ignored_records":ignored,"secret_count":secrets,"runtime_exit":runtime,"image_security_gate":ok,"phase1_security_gate":phase1_ok,"phase1_residual_risk":risk,"native_site":"NOT_RUN","native_browser":"NOT_RUN","native_financial":"NOT_RUN","release_authorized":False}
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return 0 if phase1_ok else 1
if __name__=="__main__":raise SystemExit(main(pathlib.Path(sys.argv[1])))
