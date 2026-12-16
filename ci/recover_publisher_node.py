"""Recover public publisher JS/Bench dependency identities; no application execution."""
import hashlib,json,os,pathlib,re,subprocess,urllib.parse
ROOT=pathlib.Path("/home/frappe/frappe-bench")
OUT=pathlib.Path("/tmp/node-recovery-evidence")
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(ok,message):
    if not ok:raise ValueError(message)
def record(path):
    require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT),"Invalid declaration")
    require(0<path.stat().st_size<=32*1024*1024,"Unexpected declaration size")
    raw=path.read_bytes()
    require(not re.search(rb'https?://[^\s/@]+:[^\s/@]+@',raw) and not re.search(rb'(?i)(?:_authToken|_auth)\s*[:=]',raw),"Potential credential in declaration")
    return {"path":str(path.relative_to(ROOT)),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def package_inventory(root):
    rows=[]
    if not root.is_dir():return rows
    pending=[root]
    seen=set()
    while pending:
        modules=pending.pop()
        resolved=modules.resolve()
        require(resolved.is_relative_to(ROOT),"Dependency root outside publisher")
        if resolved in seen:continue
        seen.add(resolved)
        for child in sorted(modules.iterdir()):
            if child.name.startswith("."):continue
            candidates=sorted(child.iterdir()) if child.name.startswith("@") and child.is_dir() else [child]
            for pkg in candidates:
                if not pkg.is_dir():continue
                target=pkg.resolve()
                require(target.is_relative_to(ROOT),"Dependency symlink outside publisher")
                metadata=target/"package.json"
                if not metadata.is_file():continue
                data=json.loads(metadata.read_text())
                name,version=data.get("name"),data.get("version")
                require(isinstance(name,str) and re.fullmatch(r"(?:@[a-zA-Z0-9._-]+/)?[a-zA-Z0-9._-]+",name) and isinstance(version,str) and re.fullmatch(r"[0-9][A-Za-z0-9.+_-]*",version),"Unexpected package identity")
                rows.append({"name":name,"version":version,"path":str(pkg.relative_to(ROOT)),"metadata_sha256":digest(metadata)})
                nested=target/"node_modules"
                if nested.is_dir():pending.append(nested)
                require(len(rows)<=20000,"Package inventory limit exceeded")
    return sorted(rows,key=lambda x:(x["name"],x["version"],x["path"]))
def main():
    require(os.getuid()!=0,"Publisher non-root identity required")
    OUT.mkdir()
    apps={}
    for name in ("frappe","erpnext"):
        root=ROOT/"apps"/name
        declarations=[record(root/n) for n in ("package.json","yarn.lock","package-lock.json","pnpm-lock.yaml") if (root/n).exists()]
        require(any(x["path"].endswith("package.json") for x in declarations),"Missing application JS declaration")
        package=json.loads((root/"package.json").read_text())
        deps={}
        for key in ("dependencies","devDependencies","optionalDependencies"):
            vals=package.get(key,{})
            require(isinstance(vals,dict),"Invalid dependency declaration")
            deps[key]=len(vals)
        rows=package_inventory(root/"node_modules")
        apps[name]={"declarations":declarations,"declared_counts":deps,"installed_packages":len(rows)}
        (OUT/(name+"-node-inventory.json")).write_text(json.dumps(rows,indent=2)+"\n")
    asset_root=next((p for p in (ROOT/"assets",ROOT/"sites/assets") if (p/"assets.json").is_file()),None)
    require(asset_root is not None,"Missing publisher asset manifest")
    source=asset_root.resolve()
    require(source.is_relative_to(ROOT),"Asset root outside publisher")
    manifest=asset_root/"assets.json"
    data=json.loads(manifest.read_text())
    require(isinstance(data,dict) and all(k in data for k in ("website.bundle.css","desk.bundle.js")),"Missing native asset entry")
    assets=[]
    for name,url in sorted(data.items()):
        u=urllib.parse.urlsplit(url)
        require(not u.scheme and not u.netloc and u.path.startswith("/assets/"),"Invalid local asset path")
        path=(asset_root/u.path.removeprefix("/assets/")).resolve()
        require(path.is_relative_to(ROOT) and path.is_file(),"Missing publisher bundle")
        assets.append({"name":name,"sha256":digest(path),"bytes":path.stat().st_size})
    nodes=[p for p in [*pathlib.Path("/home/frappe/.nvm/versions/node").glob("*/bin/node"),pathlib.Path("/usr/local/bin/node"),pathlib.Path("/usr/bin/node")] if p.is_file()]
    require(nodes,"Missing publisher Node executable")
    node=nodes[0]
    require(all(p.resolve()==node.resolve() for p in nodes),"Ambiguous publisher Node executable")
    yarn=node.parent/"yarn"
    require(yarn.is_file(),"Missing publisher Yarn executable")
    env={"PATH":str(node.parent)+":/usr/local/bin:/usr/bin:/bin","HOME":"/tmp"}
    node_version=subprocess.check_output([str(node),"--version"],env=env,text=True,timeout=15).strip()
    yarn_version=subprocess.check_output([str(yarn),"--version"],env=env,text=True,timeout=15).strip()
    # Match the explicit trusted publisher PATH used by native qualification.
    # Do not execute Bench, install another CLI, or search arbitrary PATH entries.
    candidates=[pathlib.Path("/home/frappe/.local/bin/bench"),ROOT/"env/bin/bench",
                pathlib.Path("/usr/local/bin/bench"),pathlib.Path("/usr/bin/bench")]
    benches=[p for p in candidates if p.is_file() and os.access(p,os.X_OK)]
    require(benches,"Publisher Bench CLI not located")
    bench=benches[0]
    trusted=(ROOT,pathlib.Path("/home/frappe/.local"),pathlib.Path("/usr/local"),pathlib.Path("/usr"))
    require(any(bench.resolve().is_relative_to(p) for p in trusted),"Publisher Bench target outside approved installation roots")
    require(all(p.resolve()==bench.resolve() for p in benches),"Ambiguous publisher Bench executable")
    # Do not initialize a site or execute Bench against customer data.
    result={"classification":"PUBLIC_PUBLISHER_NODE_AND_ASSET_PROVENANCE","apps":apps,"node_version":node_version,"node_binary_sha256":digest(node),"yarn_version":yarn_version,"bench_entrypoint_sha256":digest(bench),"bench_entrypoint_location":str(bench),"bundle_manifest_sha256":digest(manifest),"bundle_count":len(assets),"ubuntu_asset_rebuild":"NOT_RUN","release_authorized":False}
    (OUT/"assets.json").write_text(json.dumps(assets,indent=2)+"\n")
    (OUT/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
