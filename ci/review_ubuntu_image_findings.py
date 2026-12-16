"""Defensive ownership reconciliation of preserved Ubuntu image scanner metadata."""
import collections,hashlib,json,pathlib,re,sys
def load_bound(root,files,name):
    if name not in files:raise ValueError("Unbound report: "+name)
    return json.loads((root/name).read_text())
def main(root,out):
    files=set()
    for line in (root/"SHA256SUMS").read_text().splitlines():
        digest,name=line.split("  ",1);rel=pathlib.PurePosixPath(name)
        if rel.is_absolute() or ".." in rel.parts:raise ValueError("Invalid manifest path")
        name=str(rel);p=root/name
        if name in files or not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError("Artifact hash mismatch")
        files.add(name)
    read=lambda name:load_bound(root,files,"runtime-image/"+name)
    summary,t,s,g=map(read,("summary.json","trivy.json","syft.json","grype.json"))
    if summary.get("classification")!="SCOPED_UBUNTU_PYTHON_SERVICE_IMAGE_SCAN" or summary.get("release_authorized") is not False:raise ValueError("Wrong baseline scope")
    if any(summary["missing_coverage"].values()) or summary["ignored_records"] or g.get("ignoredMatches") or any(x.get("ModifiedFindings") for x in t["Results"]):raise ValueError("Incomplete or suppressed inventory")
    expected=summary["severe_counts"]
    rows={"trivy":[],"grype":[]}
    for result in t["Results"]:
        for v in result.get("Vulnerabilities") or []:
            sev=v.get("Severity","").upper()
            if sev not in {"CRITICAL","HIGH"}:continue
            rows["trivy"].append((result.get("Type","unknown"),v["PkgName"],v.get("InstalledVersion",""),sev,v.get("FixedVersion","")))
    for m in g["matches"]:
        a,v=m["artifact"],m["vulnerability"];sev=v.get("severity","").upper()
        if sev not in {"CRITICAL","HIGH"}:continue
        versions=v.get("fix",{}).get("versions") or []
        rows["grype"].append((a.get("type","unknown"),a["name"],a.get("version",""),sev,", ".join(versions)))
    report={}
    for scanner,items in rows.items():
        totals={k:sum(x[3]==k.upper() for x in items) for k in ("critical","high")}
        if totals!=expected[scanner]:raise ValueError("Scanner count mismatch")
        groups={}
        for ecosystem,name,version,severity,fix in items:
            key=(ecosystem,name,version)
            row=groups.setdefault(key,{"ecosystem":ecosystem,"package":name,"installed_version":version,"critical":0,"high":0,"fix_reported":0,"fixed_versions":set()})
            row[severity.lower()]+=1
            if fix:
                row["fix_reported"]+=1
                row["fixed_versions"].add(fix)
        ordered=sorted(groups.values(),key=lambda x:(-x["critical"],-x["high"],x["package"]))
        for row in ordered:row["fixed_versions"]=sorted(row["fixed_versions"])
        report[scanner]={"counts":totals,"groups":ordered}
    result={"classification":"DEFENSIVE_UBUNTU_IMAGE_FINDING_OWNERSHIP","source_run":49778491111,"source_artifact":16992670177,"manifest_sha256":hashlib.sha256((root/"SHA256SUMS").read_bytes()).hexdigest(),"os_packages":summary["os_packages"],"python_distributions":summary["python_distributions"],"secret_count":summary["secret_count"],"scanners":report,"release_authorized":False}
    out.write_text(json.dumps(result,indent=2)+"\n")
    for scanner,data in report.items():
        print(json.dumps({"scanner":scanner,"counts":data["counts"],"groups":data["groups"]},sort_keys=True))
if __name__=="__main__":main(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
