"""Build recovered native Desk assets and Bench CLI in a credential-free Ubuntu scratch environment."""
import base64,hashlib,json,os,pathlib,pwd,grp,re,shutil,subprocess,sys,urllib.parse
from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename,canonicalize_name
from packaging.version import Version
from ubuntu_wheel_resolution import request,MAX_METADATA
ROOT=pathlib.Path("/work")
OUT=ROOT/"node-bench-evidence"
BENCH=ROOT/"bench"
APPS=BENCH/"apps"
SOURCE=ROOT/"publisher-lock"
FRAPPE=APPS/"frappe"
ERPNEXT=APPS/"erpnext"
DIRS=(FRAPPE,ERPNEXT/"banking",ERPNEXT/"islands",ERPNEXT,FRAPPE/"island-toolchain",FRAPPE/"studio/frontend",FRAPPE/"flow")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(v,msg):
    if not v:raise ValueError(msg)
def run(label,args,cwd=ROOT,env=None,timeout=1200):
    p=subprocess.run(args,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout)
    (ROOT/(label+".log")).write_text(p.stdout)
    print(json.dumps({"stage":label,"exit":p.returncode}),flush=True)
    if p.returncode:
        print(p.stdout[-4500:],flush=True)
        raise SystemExit(p.returncode)
    return p.stdout
def env(offline=False):
    e={"HOME":str(ROOT),"PATH":"/opt/node/bin:/usr/bin:/bin","LANG":"C.UTF-8","CI":"1","YARN_CACHE_FOLDER":str(ROOT/"yarn-cache"),"npm_config_userconfig":str(ROOT/"empty.npmrc"),"npm_config_registry":"https://registry.npmjs.org","GIT_CONFIG_NOSYSTEM":"1","GIT_TERMINAL_PROMPT":"0","CYPRESS_INSTALL_BINARY":"0","PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD":"1","FRAPPE_DOCKER_BUILD":"1","FRAPPE_BENCH_ROOT":str(BENCH),"NODE_OPTIONS":"--max-old-space-size=4096","PYTHONNOUSERSITE":"1"}
    if offline:e.update(YARN_OFFLINE="true",npm_config_offline="true",PIP_NO_INDEX="1")
    return e
def lock_check(directory):
    package=directory/"package.json";lock=directory/"yarn.lock"
    require(package.is_file() and lock.is_file(),"Missing exact Yarn declarations: "+str(directory.relative_to(BENCH)))
    data=json.loads(package.read_text())
    for key in ("dependencies","devDependencies","optionalDependencies"):
        for name,value in data.get(key,{}).items():
            require(isinstance(value,str),"Non-string dependency")
            if value.startswith(("link:","file:")):
                target=(directory/value.split(":",1)[1]).resolve()
                require(target.is_relative_to(APPS.resolve()) and target.exists(),"Invalid local source dependency")
    # Each network package must be bound by the recovered lock. Yarn itself
    # verifies integrity; Git sources are permitted only at an immutable ref.
    records=0
    for block in re.split(r"\n(?=\S)",lock.read_text()):
        match=re.search(r'(?m)^  resolved "?([^"\n]+)"?$',block)
        if not match:continue
        resolved=match.group(1);u=urllib.parse.urlsplit(resolved.removeprefix("git+"))
        require(u.scheme=="https" and not(u.username or u.password or u.query) and u.port in (None,443),"Unexpected Yarn source scheme")
        if u.hostname in {"registry.yarnpkg.com","registry.npmjs.org"}:
            integrity=re.search(r"(?m)^  integrity (sha512-[A-Za-z0-9+/=]+)(?:\s|$)",block)
            # Old frozen Yarn records may bind a SHA1 tarball fragment; do not
            # silently accept those as SHA512-verified. Record the distinction.
            require(integrity is not None or re.fullmatch(r"[0-9a-f]{40}",u.fragment or ""),"Unbound registry package")
        elif u.hostname in {"github.com","codeload.github.com"}:
            require(re.search(r"(?:#|/)[0-9a-f]{40}(?:$|/)",resolved) is not None,"Mutable Git dependency")
        else:raise ValueError("Unapproved Yarn package origin")
        records+=1
    require(records>0,"Empty registry lock")
    return {"directory":str(directory.relative_to(BENCH)),"package_sha256":sha(package),"lock_sha256":sha(lock),"registry_or_git_records":records}
def verify_locks(saved):
    current=[lock_check(p) for p in DIRS]
    require(current==saved,"Recovered Yarn declarations changed")
def acquire():
    manifest=json.loads((SOURCE/"apps-manifest.json").read_text())
    for name in ("frappe","erpnext"):
        src=SOURCE/"apps"/name
        for row in manifest[name]:
            p=src/row["path"]
            require(p.resolve().is_relative_to(src.resolve()) and p.is_file() and not p.is_symlink() and sha(p)==row["sha256"],"Publisher source hash mismatch")
        shutil.copytree(src,APPS/name)
    banking_entry=ERPNEXT/"banking/src/main.tsx"
    banking_app=ERPNEXT/"banking/src/App.tsx"
    require(banking_entry.is_file() and banking_app.is_file(),"Publisher banking TSX source absent")
    (OUT/"banking-source-preflight.json").write_text(json.dumps({"classification":"RECOVERED_PUBLIC_BANKING_SOURCE","entry_sha256":sha(banking_entry),"app_sha256":sha(banking_app),"release_authorized":False},indent=2))
    sites=BENCH/"sites";sites.mkdir()
    (sites/"apps.txt").write_text("frappe\nerpnext\n")
    # Banking's proxy and Frappe Studio's socket module import these
    # public development port values during the offline production build.
    # This is an inert build fixture, not a live site or service binding.
    config=sites/"common_site_config.json"
    config.write_text(json.dumps({"webserver_port":8000,"socketio_port":9000})+"\n")
    (OUT/"synthetic-bench-config.json").write_text(json.dumps({
        "classification":"OFFLINE_BUILD_CONFIGURATION_ONLY",
        "sha256":sha(config),"production_site":"NOT_RUN","release_authorized":False
    },indent=2))

    assets=sites/"assets";assets.mkdir()
    for name in ("frappe","erpnext"):
        public=APPS/name/name/"public";require(public.is_dir(),"Missing public source")
        (assets/name).symlink_to(public,target_is_directory=True)
    (ROOT/"empty.npmrc").write_text("")
    saved=[lock_check(p) for p in DIRS]
    (OUT/"yarn-locks.json").write_text(json.dumps(saved,indent=2))
    for i,p in enumerate(DIRS):
        run(f"yarn-acquire-{i}",["yarn","install","--frozen-lockfile","--ignore-scripts","--non-interactive","--production=false"],p,env(),timeout=1200)
    verify_locks(saved)
    # Bench CLI is a separate tool environment; do not contaminate the exact
    # 226-distribution application virtual environment.
    version=(ROOT/"bench-version.txt").read_text().strip()
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",version),"Invalid observed publisher Bench version")
    wheelhouse=ROOT/"bench-wheels";wheelhouse.mkdir()
    run("bench-wheel-acquire",[sys.executable,"-m","pip","--isolated","download","--index-url","https://pypi.org/simple","--only-binary=:all:","--dest",str(wheelhouse),"frappe-bench=="+version],env=env(),timeout=600)
    rows=[]
    for p in sorted(wheelhouse.glob("*.whl")):
        name,v,_,tags=parse_wheel_filename(p.name)
        require(tags.intersection(set(sys_tags())),"Bench wheel incompatible")
        with request(f"https://pypi.org/pypi/{name}/{v}/json","pypi.org") as response:raw=response.read(MAX_METADATA+1)
        require(len(raw)<=MAX_METADATA,"Oversize registry metadata")
        m=json.loads(raw)
        require(canonicalize_name(m["info"]["name"])==name and Version(m["info"]["version"])==v,"Bench metadata identity")
        hits=[x for x in m["urls"] if x["filename"]==p.name and not x.get("yanked")]
        require(len(hits)==1 and hits[0]["digests"]["sha256"]==sha(p) and hits[0]["size"]==p.stat().st_size,"Bench wheel hash mismatch")
        rows.append({"name":name,"version":str(v),"file":p.name,"sha256":sha(p)})
    require(any(x["name"]=="frappe-bench" and x["version"]==version for x in rows),"Exact Bench distribution absent")
    (OUT/"bench-wheel-lock.json").write_text(json.dumps(rows,indent=2))
def build():
    saved=json.loads((OUT/"yarn-locks.json").read_text());verify_locks(saved)
    e=env(True)
    # Nested lifecycle calls must use the same frozen offline cache.
    wrapper=ROOT/"offline-bin";wrapper.mkdir(exist_ok=True)
    yarn=wrapper/"yarn"
    yarn.write_text('#!/bin/sh\nif [ "$#" -eq 0 ]; then exec /opt/node/bin/yarn install --offline --frozen-lockfile; fi\nif [ "$1" = install ]; then shift; exec /opt/node/bin/yarn install --offline --frozen-lockfile "$@"; fi\nexec /opt/node/bin/yarn "$@"\n')
    yarn.chmod(0o755)
    e["PATH"]=str(wrapper)+":"+e["PATH"]
    for i,p in enumerate(DIRS):
        run(f"yarn-offline-{i}",["yarn","install","--offline","--frozen-lockfile","--force","--non-interactive","--production=false"],p,e,timeout=1200)
    if os.environ.get("LIFELINE_ESBUILD_REPLACEMENT")=="1":
        run("esbuild-verified-replacement",[sys.executable,"/probe/install_esbuild_replacement.py","/work/qualified-esbuild-transfer",str(BENCH),str(OUT/"esbuild-replacement.json")],env=e)

    # Reproduce frappe.bundler.generate_assets_map: the public asset tree
    # must expose the same locally installed, frozen Node dependency tree.
    # Use relative links inside the scratch bench; no upstream source edits.
    for app in ("frappe","erpnext"):
        root=APPS/app
        modules=root/"node_modules"
        public=root/app/"public"
        link=public/"node_modules"
        require(modules.is_dir() and modules.resolve().is_relative_to(BENCH),"Missing local Node dependency tree")
        require(not link.exists() and not link.is_symlink(),"Unexpected public Node dependency path")
        link.symlink_to(os.path.relpath(modules,public),target_is_directory=True)
        require(link.resolve()==modules.resolve(),"Asset dependency link mismatch")
    css=FRAPPE/"frappe/public/node_modules/highlight.js/styles/tomorrow.css"
    require(css.is_file(),"Frozen Desk stylesheet absent")
    (OUT/"asset-links.json").write_text(json.dumps({"classification":"SCOPED_NATIVE_ASSET_LINKS","highlight_stylesheet_sha256":sha(css),"apps":["frappe","erpnext"]},indent=2))
    run("desk-build",["node","esbuild","--production","--apps","frappe,erpnext","--run-build-command"],FRAPPE,e,timeout=1800)
    run("framework-islands",["node","ui/vite/island/build-framework.js","--production"],FRAPPE,e,timeout=900)
    run("page-islands",["node","ui/vite/island/build-pages.js","--production"],FRAPPE,e,timeout=900)
    verify_locks(saved)
    assets=BENCH/"sites/assets";manifest=assets/"assets.json"
    observed=json.loads(manifest.read_text())
    require(isinstance(observed,dict) and {"desk.bundle.js","website.bundle.css"}.issubset(observed),"Missing native Desk bundles")
    rows=[]
    for name,url in sorted(observed.items()):
        u=urllib.parse.urlsplit(url)
        require(not(u.scheme or u.netloc) and u.path.startswith("/assets/"),"Invalid asset URL")
        p=(assets/u.path.removeprefix("/assets/")).resolve()
        require(p.is_relative_to(BENCH.resolve()) and p.is_file(),"Missing rebuilt asset")
        rows.append({"name":name,"sha256":sha(p),"bytes":p.stat().st_size})
    (OUT/"assets-manifest.json").write_text(json.dumps(rows,indent=2))
    expected=json.loads((ROOT/"publisher-assets.json").read_text())
    missing=sorted({x["name"] for x in expected}-set(observed))
    report={"classification":"SCOPED_UBUNTU_NATIVE_DESK_BUILD","node":"24.24.0","yarn":"1.22.22","bundles":len(rows),"publisher_bundle_names":len(expected),"missing_publisher_bundle_names":missing,"asset_manifest_sha256":sha(manifest),"native_site":"NOT_RUN","release_authorized":False}
    (OUT/"desk-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    require(not missing,"Publisher bundle coverage not complete")
    wheels=json.loads((OUT/"bench-wheel-lock.json").read_text());req=ROOT/"bench-requirements.txt"
    lines=[]
    for row in wheels:
        p=ROOT/"bench-wheels"/row["file"];require(p.parent==ROOT/"bench-wheels" and sha(p)==row["sha256"],"Bench wheel changed")
        lines.append(p.as_uri()+" --hash=sha256:"+row["sha256"])
    req.write_text("\n".join(lines)+"\n")
    target=ROOT/"bench-venv";run("bench-venv",[sys.executable,"-m","venv",str(target)])
    py=target/"bin/python"
    run("bench-install",[str(py),"-m","pip","--isolated","install","--no-index","--no-deps","--require-hashes","-r",str(req)],env=e)
    run("bench-pip-check",[str(py),"-m","pip","check"],env=e)
    actual=run("bench-version",[str(target/"bin/bench"),"--version"],env=e).strip()
    require(actual==(ROOT/"bench-version.txt").read_text().strip(),"Bench version changed")
    report.update(bench_version=actual,bench_cli="PASS",bench_pip_check="PASS")
    (OUT/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=="__main__":
    require(os.getuid()!=0 and os.getgid()!=0,"Non-root acquisition/build required")
    require(pwd.getpwuid(os.getuid()).pw_uid==os.getuid() and grp.getgrgid(os.getgid()).gr_gid==os.getgid(),"Builder identity must resolve natively")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
