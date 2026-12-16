"""Inspect the exact public publisher Flow build contract without running build hooks."""
import hashlib,importlib.metadata,json,pathlib,os,tomllib
root=pathlib.Path("/home/frappe/frappe-bench/apps/frappe/flow/harness")
out=pathlib.Path("flow-evidence");out.mkdir(exist_ok=True)
assert os.environ.get("CI_PROJECT_ID")=="90373863" and root.is_dir()
d=importlib.metadata.distribution("frappe-flow")
assert d.version=="0.1.30"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
hook=root/"hatch_build.py"
assert hook.is_file() and hook.stat().st_size<32768
config=tomllib.loads((root/"pyproject.toml").read_text())
metadata={"classification":"PUBLISHER_FLOW_BUILD_CONTRACT","version":d.version,"hook_sha256":sha(hook),"build_system":config.get("build-system"),"hatch":config.get("tool",{}).get("hatch"),"installed_record_paths":[str(p) for p in d.files or [] if not p.is_absolute() and ".." not in p.parts],"frontend_manifests":[],"prebuilt_assets":[],"publisher_tool_paths":[],"release_authorized":False}
for p in sorted(root.rglob("*")):
    rel=p.relative_to(root)
    if any(x in {"node_modules",".git",".venv","__pycache__"} for x in rel.parts) or p.is_symlink() or not p.is_file():continue
    if p.name in {"package.json","package-lock.json","yarn.lock","pnpm-lock.yaml"}:
        metadata["frontend_manifests"].append({"path":str(rel),"bytes":p.stat().st_size,"sha256":sha(p)})
        if p.name=="package.json":
            j=json.loads(p.read_text());metadata["frontend_manifests"][-1]["scripts"]=sorted(j.get("scripts",{}))
    if any(x in {"dist","build","static","public"} for x in rel.parts):
        if p.suffix in {".js",".css",".html",".map",".svg",".json",".woff2",".png"}:metadata["prebuilt_assets"].append({"path":str(rel),"bytes":p.stat().st_size,"sha256":sha(p)})
for p in pathlib.Path("/home/frappe/.nvm/versions/node").glob("*/bin/npm"):
    if p.exists():metadata["publisher_tool_paths"].append(str(p))
(out/"report.json").write_text(json.dumps(metadata,indent=2,default=str))
print(json.dumps({**metadata,"prebuilt_assets":metadata["prebuilt_assets"][:20],"prebuilt_asset_count":len(metadata["prebuilt_assets"])},indent=2,default=str))
print("Exact publisher build hook (public source):")
print(hook.read_text())
