"""Read only exact publisher image package provenance. Never output credentials or customer data."""
import hashlib, importlib.metadata, json, pathlib, re, urllib.parse
OUT=pathlib.Path("publisher-source-evidence");OUT.mkdir(exist_ok=True)
BENCH=pathlib.Path("/home/frappe/frappe-bench").resolve()
TARGETS={"frappe","erpnext","frappe-flow","gunicorn","pypika"}
def canonical(s):return re.sub(r"[-_.]+","-",s).lower()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def inspect(d):
    name=canonical(d.metadata["Name"]);row={"name":name,"version":d.version}
    raw=d.read_text("direct_url.json")
    if raw:
        obj=json.loads(raw);p=urllib.parse.urlsplit(obj.get("url",""))
        if p.scheme=="file":
            q=pathlib.Path(urllib.parse.unquote(p.path)).resolve()
            row["origin"]={"kind":"LOCAL_IMAGE_PATH","within_bench":q.is_relative_to(BENCH),"exists":q.exists()}
            if q.is_relative_to(BENCH):
                row["origin"]["bench_relative_path"]=str(q.relative_to(BENCH))
                for fn in ("pyproject.toml","setup.py","setup.cfg","LICENSE","license.txt"):
                    f=q/fn
                    if f.is_file() and not f.is_symlink() and f.stat().st_size<=1024*1024:row.setdefault("local_build_inputs",[]).append({"name":fn,"sha256":sha(f),"bytes":f.stat().st_size})
        elif p.scheme=="https" and p.hostname in {"github.com","gitlab.com","files.pythonhosted.org","pypi.org"} and not(p.username or p.password or p.query or p.fragment or p.port not in (None,443)) and re.fullmatch(r"/[A-Za-z0-9_.%/-]+",p.path):
            row["origin"]={"kind":"PUBLIC_HTTPS_REFERENCE","url":urllib.parse.urlunsplit(("https",p.hostname,p.path,"",""))}
        else:row["origin"]={"kind":"REDACTED_NONPUBLIC_OR_UNSUPPORTED_REFERENCE"}
        vcs=obj.get("vcs_info",{})
        if re.fullmatch(r"[a-fA-F0-9]{40,64}",vcs.get("commit_id","")):row["vcs_commit"]=vcs["commit_id"]
        hashes=obj.get("archive_info",{}).get("hashes",{})
        if re.fullmatch(r"[a-f0-9]{64}",hashes.get("sha256","")):row["archive_sha256"]=hashes["sha256"]
    else:row["origin"]={"kind":"NO_DIRECT_URL_METADATA"}
    # Inventory only package source and distribution metadata paths in its own installed closure.
    files=[]
    for rel in d.files or []:
        if rel.is_absolute() or ".." in rel.parts or not re.fullmatch(r"[A-Za-z0-9_.+@/-]+",str(rel)):continue
        p=pathlib.Path(d.locate_file(rel))
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(BENCH):continue
        if p.name=="direct_url.json" or p.suffix in {".pyc",".pyo"} or p.stat().st_size>64*1024*1024:continue
        files.append({"path":str(rel),"bytes":p.stat().st_size,"sha256":sha(p)})
    if len(files)>20000:raise ValueError("Unexpected distribution inventory size")
    row["installed_file_count"]=len(files)
    row["installed_inventory_sha256"]=hashlib.sha256(json.dumps(sorted(files,key=lambda x:x["path"]),sort_keys=True,separators=(",",":")).encode()).hexdigest()
    (OUT/(name+"-inventory.json")).write_text(json.dumps(files,indent=2)+"\n")
    return row
rows=[inspect(d) for d in importlib.metadata.distributions() if d.metadata.get("Name") and canonical(d.metadata["Name"]) in TARGETS]
if {x["name"] for x in rows}!=TARGETS:raise SystemExit("Publisher source inputs missing")
report={"classification":"EXACT_PUBLISHER_IMAGE_SOURCE_METADATA_AND_INSTALLED_HASHES","publisher_image":"sha256:de6a89a1f2ea3fd5268ecdccda8ce8d42880abba1545238726dbc055f9c3df41","packages":sorted(rows,key=lambda x:x["name"]),"source_rebuild":"NOT_RUN","release_authorized":False}
(OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
