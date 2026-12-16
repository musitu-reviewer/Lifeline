"""Offline install of one hash-bound upstream Tar package into disposable npm."""
import base64,hashlib,json,pathlib,shutil,sys,tarfile,tempfile
root=pathlib.Path("/opt/node/lib/node_modules/npm")
target=root/"node_modules/tar"
source=pathlib.Path(sys.argv[1]); report=json.loads((source/"input.json").read_text())
def need(v,m):
    if not v:raise ValueError(m)
def snapshot():
    # Include all other regular file contents, symlink destinations and modes.
    rows={}
    for p in sorted(root.rglob("*")):
        if p==target or target in p.parents:continue
        if p.is_symlink():value=["symlink",str(p.readlink())]
        elif p.is_file():value=["file",hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mode&0o777]
        elif p.is_dir():continue
        else:raise ValueError("Unexpected npm tree entry")
        rows[str(p.relative_to(root))]=value
    return rows
raw=(source/"tar-qualified.tgz").read_bytes()
need(hashlib.sha256(raw).hexdigest()==report["archive_sha256"] and "sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode()==report["archive_integrity"],"Transfer digest mismatch")
need(report["classification"]=="SCOPED_NPM_TAR_TARGETED_INPUT" and report["release_authorized"] is False,"Wrong scope")
need(json.loads((root/"package.json").read_text())["version"]==report["baseline_npm"] and json.loads((target/"package.json").read_text())["version"]==report["baseline_tar"],"Baseline mismatch")
before=snapshot()
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp)
    with tarfile.open(source/"tar-qualified.tgz") as t:
        for m in t.getmembers():
            p=pathlib.PurePosixPath(m.name)
            need(not p.is_absolute() and ".." not in p.parts and p.parts[0]=="package" and (m.isfile() or m.isdir()),"Unsafe archive entry")
        t.extractall(folder,filter="data")
    pkg=json.loads((folder/"package/package.json").read_text())
    need(pkg["name"]=="tar" and pkg["version"]==report["candidate_tar"][0]["version"],"Replacement identity")
    shutil.rmtree(target)
    shutil.copytree(folder/"package",target)
after=snapshot()
need(before==after,"Non-Tar npm file changed")
proof={"classification":"SCOPED_TARGETED_TAR_INSTALL","unchanged_npm_files":len(before),"unchanged_npm_manifest_sha256":hashlib.sha256((root/"package.json").read_bytes()).hexdigest(),"tar_version":pkg["version"],"archive_sha256":report["archive_sha256"],"non_tar_npm_tree_unchanged":True,"release_authorized":False}
dest=pathlib.Path("/opt/node-provenance")
(dest/"npm-tar-candidate.json").write_text(json.dumps(report,indent=2)+"\n")
(dest/"npm-tar-install.json").write_text(json.dumps(proof,indent=2)+"\n")
print(json.dumps(proof))
