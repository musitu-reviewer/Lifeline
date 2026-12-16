"""Read-only exact rebuilt binary identity in combined runtime."""
import hashlib,json,os,pathlib,subprocess,sys
def require(v,m):
    if not v:raise ValueError(m)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
root=pathlib.Path("/work/bench")
r=json.loads(pathlib.Path(sys.argv[1]).read_text())
require(os.getuid()!=0 and r["classification"]=="SCOPED_INSTALLED_ESBUILD_FIXED_GO_REPLACEMENT" and r["release_authorized"] is False,"Wrong probe context")
require(r["installed_paths"] and r["replacement_sha256"]!=r["previous_binary_sha256"],"Missing verified replacements")
for rel in r["installed_paths"]:
    p=root/rel
    require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root) and sha(p)==r["replacement_sha256"],"Combined image esbuild binary differs")
    require(subprocess.check_output([str(p),"--version"],text=True).strip()=="0.14.54","Combined runtime esbuild incompatible")
print(json.dumps({"classification":"SCOPED_COMBINED_ESBUILD_NATIVE_IDENTITY","verified_copies":len(r["installed_paths"]),"binary_sha256":r["replacement_sha256"],"go":"1.27.5","release_authorized":False}))
