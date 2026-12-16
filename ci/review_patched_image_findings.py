"""Defensive ownership reconciliation of preserved Ubuntu image scanner metadata."""
import collections,hashlib,json,pathlib,re,sys
def load_bound(root,files,name):
    if name not in files:raise ValueError("Unbound report: "+name)
    return json.loads((root/name).read_text())
def main(root,out,source_run=49785449942,source_artifact=16994066300,guest_path=None):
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
    # Bind severe binary matches to their recorded SBOM locations. Only paths
    # under known system and candidate roots are accepted; no raw match data.
    binary_owners={}
    for m in g["matches"]:
        a,v=m["artifact"],m["vulnerability"]
        sev=v.get("severity","").upper()
        if sev not in {"CRITICAL","HIGH"} or a.get("type") not in {"go-module","binary","npm"}:continue
        locations=sorted({loc.get("path","") for loc in a.get("locations",[]) if isinstance(loc,dict) and isinstance(loc.get("path"),str)})
        if not locations:
            ids={x.get("id"):x for x in s["artifacts"]}
            locations=sorted({loc.get("path","") for loc in ids.get(a.get("id"),{}).get("locations",[]) if isinstance(loc,dict) and isinstance(loc.get("path"),str)})
        safe=[]
        for path in locations:
            pp=pathlib.PurePosixPath(path)
            if pp.is_absolute() and ".." not in pp.parts and path.startswith(("/usr/","/lib/","/opt/","/work/","/bin/","/sbin/")) and len(path)<=512:safe.append(path)
        key=(a.get("type"),a["name"],a["version"],tuple(safe))
        row=binary_owners.setdefault(key,{"ecosystem":key[0],"package":key[1],"version":key[2],"paths":list(key[3]),"critical":0,"high":0})
        row[sev.lower()]+=1
    owners=sorted(binary_owners.values(),key=lambda row:(-row["critical"],-row["high"],row["package"]))
    print(json.dumps({"binary_ownership":owners},sort_keys=True))
    result={"classification":"DEFENSIVE_UBUNTU_IMAGE_FINDING_OWNERSHIP","source_run":source_run,"source_artifact":source_artifact,"manifest_sha256":hashlib.sha256((root/"SHA256SUMS").read_bytes()).hexdigest(),"os_packages":summary["os_packages"],"python_distributions":summary["python_distributions"],"secret_count":summary["secret_count"],"scanners":report,"binary_ownership":owners,"release_authorized":False}
    py=read("python-inventory.json")
    selected={name:version for name,version in py.items() if re.sub(r"[-_.]+","-",name).lower() in {"opencv-python-headless","opencv-python","numpy","setuptools","pdfkit","scikit-build","cmake","ninja"}}
    if not any(re.sub(r"[-_.]+","-",name).lower()=="opencv-python-headless" for name in selected):raise ValueError("OpenCV wheel owner missing")
    result["selected_python_versions"]=selected
    print(json.dumps({"selected_python_versions":selected},sort_keys=True))
    if guest_path is not None:
        guest=pathlib.Path(guest_path);verified=set()
        for line in (guest/"SHA256SUMS").read_text().splitlines():
            digest,name=line.split("  ",1);rel=pathlib.PurePosixPath(name);path=guest/rel
            if rel.is_absolute() or ".." in rel.parts or not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError("Guest evidence mismatch")
            verified.add(str(rel))
        if not {"mount-package-versions.tsv","report.json","mount-binary-sha256.txt"}.issubset(verified):raise ValueError("Guest scope evidence missing")
        guest_report=json.loads((guest/"report.json").read_text())
        if guest_report.get("actual_mount")!="PASS" or guest_report.get("actual_unmount")!="PASS":raise ValueError("Guest mount not qualified")
        if "runtime-image/dpkg.tsv" not in files:raise ValueError("Runtime package inventory unbound")
        inv={r[0].split(":")[0]:r[1] for line in (root/"runtime-image/dpkg.tsv").read_text().splitlines() if (r:=line.split("\t"))[2]=="installed"}
        guest_versions={r[0].split(":")[0]:r[1] for line in (guest/"mount-package-versions.tsv").read_text().splitlines() if len(r:=line.split("\t"))==2}
        if set(guest_versions)!={"util-linux","mount","libmount1"}:raise ValueError("Guest package closure unexpected")
        comparison={k:{"guest":v,"runtime":inv.get(k),"match":inv.get(k)==v} for k,v in guest_versions.items()}
        result["mount_reconciliation"]={"versions":comparison,"all_versions_match":all(x["match"] for x in comparison.values()),"exact_runtime_binary_hash_match":"NOT_RUN","guest_mount":"PASS"}
        def mount_hashes(path):
            entries={}
            for line in path.read_text().splitlines():
                m=re.fullmatch(r"([0-9a-f]{64})  (.+)",line)
                if not m:raise ValueError("Invalid binary hash line")
                name=pathlib.PurePosixPath(m[2]).name
                if name not in {"mount","umount","findmnt","unshare"}:continue
                if name in entries:raise ValueError("Duplicate mount binary evidence")
                entries[name]=m[1]
            if set(entries)!={"mount","umount","findmnt","unshare"}:raise ValueError("Missing exact mount binaries")
            return entries
        if "runtime-image/runtime-binary-sha256.txt" not in files:raise ValueError("Runtime binary evidence not bound")
        expected_hashes=mount_hashes(guest/"mount-binary-sha256.txt")
        observed_hashes=mount_hashes(root/"runtime-image/runtime-binary-sha256.txt")
        result["mount_reconciliation"]["binary_matches"]={k:expected_hashes[k]==observed_hashes[k] for k in sorted(expected_hashes)}
        result["mount_reconciliation"]["exact_runtime_binary_hash_match"]="PASS" if expected_hashes==observed_hashes else "FAIL"
        print(json.dumps({"mount_reconciliation":result["mount_reconciliation"]},sort_keys=True))
    out.write_text(json.dumps(result,indent=2)+"\n")
    for scanner,data in report.items():
        print(json.dumps({"scanner":scanner,"counts":data["counts"],"groups":data["groups"]},sort_keys=True))
if __name__=="__main__":main(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]),guest_path=sys.argv[3] if len(sys.argv)>3 else None)
