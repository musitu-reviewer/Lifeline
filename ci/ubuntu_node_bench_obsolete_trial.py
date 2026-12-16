"""Trial removal of an obsolete direct build dependency only if source and graph prove it unused."""
import json, pathlib, re, sys
import ubuntu_node_bench as original
import ubuntu_node_bench_zero_trial as security
OUT=original.OUT
NAME="@vue/component-compiler"
def require(ok,msg):
    if not ok:raise ValueError(msg)
def write(name,obj):
    (OUT/name).write_text(json.dumps(obj,indent=2)+"\n")
def source_usage():
    manifest=json.loads((original.SOURCE/"apps-manifest.json").read_text())
    pattern=re.compile(rb"(?<![A-Za-z0-9_/@-])@vue/component-compiler(?![A-Za-z0-9_-])")
    references=[]
    count=0
    for app in ("frappe","erpnext"):
        for row in manifest[app]:
            rel=pathlib.PurePosixPath(row["path"])
            if rel.name in ("yarn.lock","package-lock.json","pnpm-lock.yaml"):continue
            if rel.as_posix()=="package.json" and app=="frappe":continue
            p=original.SOURCE/"apps"/app/rel
            require(p.is_file() and original.sha(p)==row["sha256"],"Source provenance mismatch")
            count+=1
            if pattern.search(p.read_bytes()):references.append(app+"/"+rel.as_posix())
    return count,references
def installed_refs():
    references=[]
    for directory in original.DIRS:
        modules=directory/"node_modules"
        for package in modules.rglob("package.json"):
            if not package.is_file() or package.is_symlink():continue
            try: data=json.loads(package.read_text())
            except (ValueError,UnicodeError):continue
            if not isinstance(data,dict) or not data.get("name"):continue
            for group in ("dependencies","optionalDependencies","peerDependencies"):
                if NAME in (data.get(group) or {}):
                    references.append({"package":data["name"],"group":group,"directory":str(directory.relative_to(original.BENCH))})
    return references
def check_absent():
    leftovers=[]
    for directory in original.DIRS:
        for package in (directory/"node_modules").rglob("package.json"):
            if not package.is_file() or package.is_symlink():continue
            try: data=json.loads(package.read_text())
            except (ValueError,UnicodeError):continue
            if not isinstance(data,dict):continue
            if data.get("name")==NAME or (data.get("name")=="loader-utils" and data.get("version")=="0.2.17"):
                leftovers.append(str(package.relative_to(original.BENCH)))
    require(not leftovers,"Obsolete dependency still installed")
def acquire():
    original.acquire()
    count,source=source_usage()
    graph=installed_refs()
    manifest=original.FRAPPE/"package.json"
    doc=json.loads(manifest.read_text())
    for directory in original.DIRS:
        if directory==original.FRAPPE:continue
        data=json.loads((directory/"package.json").read_text())
        for group in ("dependencies","devDependencies","optionalDependencies","peerDependencies"):
            if NAME in (data.get(group) or {}):graph.append({"package":str(directory.relative_to(original.BENCH)),"group":group})
    report={"classification":"SCOPED_OBSOLETE_COMPILER_USAGE_REVIEW","source_files_checked":count,"source_references":source,"inbound_dependency_references":graph,"original_manifest_sha256":original.sha(manifest),"release_authorized":False}
    write("obsolete-compiler-review.json",report)
    require(not source and not graph,"Compiler has a source or dependency consumer; removal forbidden")
    require(doc["dependencies"].get(NAME)=="^4.2.4","Unexpected compiler declaration")
    del doc["dependencies"][NAME]
    manifest.write_text(json.dumps(doc,indent=2)+"\n")
    report["derived_manifest_sha256"]=original.sha(manifest)
    write("obsolete-compiler-review.json",report)
    original.run("obsolete-compiler-resolve",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],original.FRAPPE,original.env(),timeout=1200)
    check_absent()
    security.acquire_parser()
    original.run("security-lock-derivation",["/opt/node/bin/node","/probe/yarn_security_overlay.cjs","apply"],env=original.env(),timeout=1800)
    overlay=json.loads((OUT/"security-overlay.json").read_text())
    changed={x["directory"] for x in overlay["changes"]}
    for i,p in enumerate(original.DIRS):
        if str(p.relative_to(original.BENCH)) in changed:
            original.run(f"security-yarn-resolve-{i}",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],p,original.env(),timeout=1200)
    # Preserve the actual resolved lock graph even when strict readback fails.
    for i,p in enumerate(original.DIRS):
        original.lock_check(p)
        (OUT/f"resolved-before-readback-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (OUT/f"resolved-before-readback-{i}.json").write_bytes((p/"package.json").read_bytes())
    original.run("security-lock-readback",["/opt/node/bin/node","/probe/yarn_security_overlay.cjs","verify"],env=original.env(True))
    saved=[original.lock_check(p) for p in original.DIRS]
    write("yarn-locks.json",saved)
    for i,p in enumerate(original.DIRS):
        (OUT/f"derived-yarn-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (OUT/f"derived-package-{i}.json").write_bytes((p/"package.json").read_bytes())
    check_absent()
def build():
    security.build()
    check_absent()
    report=json.loads((OUT/"report.json").read_text())
    report.update(obsolete_compiler_graph_absent=True,legacy_loader_utils_absent=True,full_candidate_scan="NOT_RUN",release_authorized=False)
    write("report.json",report)
    print(json.dumps(report))
if __name__=="__main__":
    require(original.os.getuid()!=0 and original.os.getgid()!=0,"Non-root trial required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
