"""Private CI recovery from the exact public publisher image, not a new upstream checkout."""
import hashlib,importlib.metadata,json,pathlib,shutil,tarfile
from publisher_lock import main as lock_main
ROOT=pathlib.Path("/home/frappe/frappe-bench")
OUT=pathlib.Path("publisher-lock")
FORKS={"gunicorn":"54b59ca884c79dcf04d4882658a32bbaf17e999f","pypika":"7ef6e40215d46cd531e8c4e58650b84c11abbd04"}
APP_HASHES={"frappe":"058fa2e1fdbf63c39eaac4cc0a10fcdc3011157f99d7142955097dfe7293e23d","erpnext":"8d0444a718fe392e33d52ca5e50fa29742343af408b561d2e75385b34829a6d7","frappe-flow":"ca90b4c9d9e374a0e30b692df3469757402ed43affaf67adc63854e7c87da3a9"}
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    lock_main()
    forks=OUT/"forks";forks.mkdir()
    for name,commit in FORKS.items():
        d=importlib.metadata.distribution(name)
        meta=json.loads(d.read_text("direct_url.json"))
        if meta["vcs_info"]["commit_id"]!=commit:raise ValueError("Fork commit mismatch")
        if "Root-Is-Purelib: true" not in d.read_text("WHEEL"):raise ValueError("Fork native wheel cannot be repacked")
        target=forks/name;target.mkdir()
        records=[]
        for rel in d.files or []:
            if rel.is_absolute() or ".." in rel.parts:continue
            if rel.suffix in {".pyc",".pyo"} or rel.name=="RECORD":continue
            p=pathlib.Path(d.locate_file(rel)).resolve()
            if not p.is_relative_to(ROOT) or not p.is_file() or p.stat().st_size>16*1024*1024:raise ValueError("Invalid publisher fork file")
            if p.suffix in {".so",".dll",".dylib"}:raise ValueError("Native fork not portable")
            dst=target/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dst)
            records.append({"path":str(rel),"sha256":sha(dst)})
        if not any(r["path"].endswith(".dist-info/WHEEL") for r in records):raise ValueError("Missing publisher metadata")
        (OUT/(name+"-fork-manifest.json")).write_text(json.dumps({"commit":commit,"files":records},indent=2))
    # Public app source only. Never collect site configuration, database data,
    # environment files, dependency caches, Git credentials or build output.
    paths={"frappe":ROOT/"apps/frappe","erpnext":ROOT/"apps/erpnext","frappe-flow":ROOT/"apps/frappe/flow/harness"}
    manifests={}
    excluded={"node_modules",".git","__pycache__",".venv",".env","dist","build",".cache","logs","sites"}
    for name,src in paths.items():
        if sha(src/"pyproject.toml")!=APP_HASHES[name]:raise ValueError("Publisher build declaration mismatch")
        target=OUT/"apps"/name;target.mkdir(parents=True)
        records=[]
        for p in sorted(src.rglob("*")):
            rel=p.relative_to(src)
            # frappe/build is a declared application module, not a generated
            # build directory. Admit only this exact publisher source subtree;
            # all nested caches, build output and private paths remain excluded.
            if any((x in excluded and not (name=="frappe" and i==1 and rel.parts[:2]==("frappe","build"))) or x.startswith(".env") or x in {"site_config.json","common_site_config.json"} for i,x in enumerate(rel.parts)):continue
            if p.is_symlink() or not p.is_file():continue
            if p.suffix in {".pyc",".pyo",".so",".dll",".dylib"}:continue
            if p.stat().st_size>16*1024*1024:raise ValueError("Oversize publisher source file")
            # Restrict to public source, templates, docs, schemas and build declarations.
            if p.suffix.lower() not in {".py",".json",".js",".ts",".tsx",".jsx",".mts",".cts",".vue",".html",".css",".scss",".less",".txt",".md",".rst",".toml",".yaml",".yml",".csv",".po",".sql",".svg",".png",".jpg",".jpeg",".gif",".woff",".woff2",".ttf",".lock",".xml",".ini",".cfg",".sh",".map",".ico",".webp",".mo",".mjs",".cjs",".patch"} and p.name not in {"LICENSE","MANIFEST.in","Makefile","Dockerfile"}:continue
            if p.name.lower() in {"credentials.json","secrets.json","id_rsa","id_ed25519"}:continue
            dest=target/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
            records.append({"path":str(rel),"sha256":sha(dest),"bytes":dest.stat().st_size})
        if name in {"frappe","erpnext"}:
            # Check the actual publisher module list, not a synthetic stub.
            # Every module required by native schema synchronization must
            # retain its package entry point in the reconstructed source.
            module_list=src/name/"modules.txt"
            recovered={row["path"] for row in records}
            if not module_list.is_file() or f"{name}/modules.txt" not in recovered:
                raise ValueError("Publisher module declaration missing: "+name)
            required_modules={f"{name}/{line.strip().lower().replace(' ','_').replace('-','_')}/__init__.py" for line in module_list.read_text().splitlines() if line.strip() and not line.lstrip().startswith("#")}
            missing=required_modules-recovered
            if not required_modules or missing:
                raise ValueError("Native application module recovery incomplete: "+repr(sorted(missing)))
            if name=="frappe" and "frappe/build/__init__.py" not in recovered:
                raise ValueError("Exact Frappe Build application source missing")
        if name=="erpnext":
            required={"banking/index.html","banking/src/main.tsx","banking/src/App.tsx"}
            if not required.issubset({x["path"] for x in records}):raise ValueError("Banking frontend source incomplete in exact publisher recovery")
        manifests[name]=records
        if not any(x["path"] in {"LICENSE","license.txt"} for x in records):raise ValueError("Missing public source license")
    (OUT/"apps-manifest.json").write_text(json.dumps(manifests,indent=2))
    print(json.dumps({"classification":"PUBLISHER_SOURCE_RECOVERY_SCOPED","apps":{k:len(v) for k,v in manifests.items()},"forks":list(FORKS),"release_authorized":False}))
if __name__=="__main__":main()
