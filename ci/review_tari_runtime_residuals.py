"""Read-only reconciliation of the exact preserved synthetic model image scan."""
import collections,json,pathlib,sys
from collect_release_dossier import inventory,read,require
from verify_tari_runtime_image import coverage

def review(root):
    bound=inventory(root)
    required={"report.json","trivy.json","syft.json","grype.json","dpkg.tsv","secret-count.json","image-id.txt","scan-image-id.txt","inference-image-id.txt"}
    require(required.issubset(bound),"Missing bound scanner evidence")
    report=read(root,"report.json","SCOPED_EXACT_TARI_MODEL_IMAGE_QUALIFICATION")
    image=(root/"image-id.txt").read_text().strip()
    require(image==report["image_id"]==(root/"scan-image-id.txt").read_text().strip()==(root/"inference-image-id.txt").read_text().strip(),"Image identity mismatch")
    t,s,g=(read(root,p) for p in ("trivy.json","syft.json","grype.json"))
    results=coverage((root/"dpkg.tsv").read_text(),t,s,g,read(root,"secret-count.json")["detected"])
    require(all(report[k]==v for k,v in results.items()),"Preserved scan result differs")
    rows=[]
    for target in t["Results"]:
        for v in target.get("Vulnerabilities") or []:
            severity=v.get("Severity","").upper()
            if severity in {"HIGH","CRITICAL"}:
                rows.append({"scanner":"trivy","name":v["PkgName"],"installed":v["InstalledVersion"],"fixed":v.get("FixedVersion") or None,"severity":severity,"type":target.get("Type")})
    for m in g["matches"]:
        v,a=m["vulnerability"],m["artifact"]
        severity=v.get("severity","").upper()
        if severity in {"HIGH","CRITICAL"}:
            rows.append({"scanner":"grype","name":a["name"],"installed":a["version"],"fixed":v.get("fix",{}).get("versions") or [],"severity":severity,"type":a["type"]})
    counts={k:{z:sum(x["scanner"]==k and x["severity"]==z.upper() for x in rows) for z in ("critical","high")} for k in ("trivy","grype")}
    require(counts==results["severe_counts"],"Residual owner count mismatch")
    return {"classification":"SCOPED_TARI_RUNTIME_RESIDUAL_OWNER_REVIEW","image_id":image,"verified_files":len(bound),"severe_counts":counts,"owners":rows,"remediation":"NOT_RUN","release_authorized":False}
if __name__=="__main__":
    root,out=map(pathlib.Path,sys.argv[1:])
    r=review(root)
    out.write_text(json.dumps(r,indent=2)+"\n")
    print(json.dumps(r))
