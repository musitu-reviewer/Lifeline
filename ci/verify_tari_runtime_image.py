"""Independent, fail-closed review of the complete model image and inference evidence."""
import json,pathlib,re,sys,math
from verify_p0_scan import trivy_debian_version
def require(v,m):
    if not v:raise ValueError(m)
def coverage(inventory,t,s,g,secret_count):
    expected=set()
    for line in inventory.splitlines():
        name,version,status=line.split("\t")
        if status=="installed":expected.add((name.split(":")[0],version))
    require(expected,"Empty model runtime package inventory")
    require(t.get("Metadata",{}).get("OS",{}).get("Family")=="ubuntu" and str(t["Metadata"]["OS"]["Name"])=="26.04","Unexpected Trivy OS identity")
    require(s.get("distro",{}).get("id")=="ubuntu" and str(s["distro"]["versionID"])=="26.04","Unexpected Syft OS identity")
    require(isinstance(t.get("Results"),list) and t["Results"] and isinstance(s.get("artifacts"),list) and s["artifacts"] and isinstance(g.get("matches"),list),"Missing scanner records")
    tp={(p["Name"].split(":")[0],trivy_debian_version(p)) for row in t["Results"] if row.get("Class")=="os-pkgs" for p in row.get("Packages") or []}
    sp={(p["name"].split(":")[0],p["version"]) for p in s["artifacts"] if p.get("type")=="deb"}
    missing={"trivy":sorted(expected-tp),"syft_grype_input":sorted(expected-sp)}
    ignored=len(g.get("ignoredMatches") or [])+sum(len(row.get("ModifiedFindings") or []) for row in t["Results"])
    a=[v.get("Severity","").upper() for row in t["Results"] for v in row.get("Vulnerabilities") or []]
    b=[v["vulnerability"].get("severity","").upper() for v in g["matches"]]
    counts={k:{"critical":rows.count("CRITICAL"),"high":rows.count("HIGH")} for k,rows in (("trivy",a),("grype",b))}
    require(type(secret_count) is int and secret_count>=0,"Invalid secret count")
    return {"installed_packages":len(expected),"missing_coverage":missing,"severe_counts":counts,"ignored_records":ignored,"secret_count":secret_count,"model_image_security_gate":not any(missing.values()) and ignored==0 and secret_count==0 and all(x=={"critical":0,"high":0} for x in counts.values())}
def review(root):
    def load(name):return json.loads((root/name).read_text())
    image=(root/"image-id.txt").read_text().strip()
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",image) and image==(root/"inference-image-id.txt").read_text().strip()==(root/"scan-image-id.txt").read_text().strip(),"Model scan/inference image identity differs")
    model=load("gateway-model-build.json")
    require(model["classification"]=="SCOPED_TARI_GATEWAY_MODEL_BUILD" and model["offline_build"]=="PASS" and model["release_authorized"] is False,"Unqualified model build")
    hashes=dict((path,digest) for digest,path in (line.split() for line in (root/"image-payload-sha256.txt").read_text().splitlines()))
    require(hashes=={"/opt/llama-server":model["server_sha256"],"/model.gguf":model["model_sha256"]} and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in hashes.values()),"Actual model executable or model bytes differ")
    require(load("grype-db.json")["valid"] is True,"Invalid vulnerability database")
    result=coverage((root/"dpkg.tsv").read_text(),load("trivy.json"),load("syft.json"),load("grype.json"),load("secret-count.json")["detected"])
    p=load("inference.json")
    require(p["classification"]=="SCOPED_EXACT_MODEL_IMAGE_INFERENCE" and p["release_authorized"] is False and p["startup"]=="PASS" and p["labels"]==["A","D","N"] and len(p["request_latency_ms"])==3 and all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=5000 for x in p["request_latency_ms"]),"Actual offline model probe failed")
    report={"classification":"SCOPED_EXACT_TARI_MODEL_IMAGE_QUALIFICATION","image_id":image,**result,"model_sha256":model["model_sha256"],"server_sha256":model["server_sha256"],"inference":"PASS","application_gateway":"NOT_RUN","static_cpp_dependency_audit":"NOT_ESTABLISHED","physical_audio":"NOT_RUN","release_authorized":False}
    return report
def main(root):
    report=review(root)
    (root/"report.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report))
    return 0 if report["model_image_security_gate"] else 1
if __name__=="__main__":raise SystemExit(main(pathlib.Path(sys.argv[1])))
