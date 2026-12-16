"""Verify complete scanner inventories and zero severe Tar records."""
import json,pathlib,sys
root=pathlib.Path(sys.argv[1])
def load(p):return json.loads(p.read_text())
def need(v,m):
    if not v:raise ValueError(m)
info=load(root/"input.json")
def fixed(v):
    try:a,b,c=map(int,v.split("."))
    except ValueError:return False
    return (a,b,c)>=(7,5,24) and a==7 or (a,b,c)>=(8,0,2) and a==8
def review(folder):
    t,s,g=[load(folder/n) for n in ("trivy.json","syft.json","grype.json")]
    need(not g.get("ignoredMatches") and not any(x.get("ModifiedFindings") for x in t["Results"]),"Scanner suppression")
    need(t["Results"] and s["artifacts"] and isinstance(g["matches"],list),"Incomplete scan")
    tv=[v for row in t["Results"] if row.get("Type") in ("node-pkg","npm","yarn") for v in row.get("Vulnerabilities") or [] if v["PkgName"]=="tar" and v["Severity"].upper() in ("HIGH","CRITICAL")]
    gv=[v for v in g["matches"] if v["artifact"]["type"]=="npm" and v["artifact"]["name"]=="tar" and v["vulnerability"]["severity"].upper() in ("HIGH","CRITICAL")]
    inv=[{"version":a["version"],"paths":[p.get("path","") for p in a.get("locations",[])]} for a in s["artifacts"] if a["type"]=="npm" and a["name"]=="tar"]
    need(inv and any("/opt/node/lib/node_modules/npm/node_modules/tar/package.json" in x["paths"] for x in inv),"Tar owner missing from SBOM")
    ti=[p for row in t["Results"] if row.get("Type") in ("node-pkg","npm","yarn") for p in row.get("Packages") or [] if p["Name"]=="tar"]
    need(ti,"Tar owner missing from Trivy package inventory")
    return {"image_id":(folder/"image-id.txt").read_text().strip(),"trivy":{"high":sum(v["Severity"].upper()=="HIGH" for v in tv),"critical":sum(v["Severity"].upper()=="CRITICAL" for v in tv)},"grype":{"high":sum(v["vulnerability"]["severity"].upper()=="HIGH" for v in gv),"critical":sum(v["vulnerability"]["severity"].upper()=="CRITICAL" for v in gv)},"tar_inventory":inv,"trivy_tar_versions":sorted(set(p["Version"] for p in ti))}
base=review(root/"baseline");after=review(root/"candidate")
need(any(x["version"]=="7.5.22" for x in base["tar_inventory"]),"Baseline not reproduced")
need(base["trivy"]["high"]>0 and base["grype"]["high"]>0,"Baseline severe Tar findings not reproduced")
need(base["image_id"]!=after["image_id"],"No changed image")
need(all(fixed(x["version"]) for x in after["tar_inventory"]) and all(fixed(v) for v in after["trivy_tar_versions"]),"Unpatched Tar inventory")
need(all(after[k]=={"high":0,"critical":0} for k in ("trivy","grype")),"Residual severe Tar findings")
for name in ("trivy-version.txt","grype-db.json"):
    need((root/"baseline"/name).read_bytes()==(root/"candidate"/name).read_bytes(),"Scanner database changed")
smoke=load(root/"runtime-smoke.json")
need(smoke["archive_roundtrip"]==smoke["offline_npm_pack_install"]==smoke["yarn"]=="PASS" and smoke["npm"]==info["candidate_npm"] and smoke["yarn_offline_frozen_install"]=="PASS" and smoke["non_tar_npm_tree_unchanged"] is True,"Missing runtime smoke")
report={"classification":"SCOPED_NPM_BUNDLED_TAR_DUAL_SCAN_QUALIFICATION","baseline":base,"candidate":after,"same_scanner_database":True,"all_tar_high_findings":"PASS","runtime_smoke":smoke,"full_combined_image":"NOT_RUN","release_authorized":False}
(root/"report.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
