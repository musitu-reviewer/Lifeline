"""Trace exact publisher Yarn dependency provenance without running scripts."""
import csv,hashlib,json,os,pathlib,re,shlex
ROOT=pathlib.Path("/home/frappe/frappe-bench/apps")
OUT=pathlib.Path("node-contract-evidence");OUT.mkdir(exist_ok=True)
assert os.environ.get("CI_PROJECT_ID")=="90373863"
def parse(path):
    entries={};current=None;section=None
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):continue
        if not line[0].isspace() and line.endswith(":"):
            keys=next(csv.reader([line[:-1]],skipinitialspace=True))
            current={"selectors":keys,"dependencies":{}}
            for key in keys:
                if key in entries:raise ValueError("Duplicate Yarn selector")
                entries[key]=current
            section=None
        elif current is not None and line.startswith("  ") and not line.startswith("    "):
            section=line.strip()
            if section.startswith("version "):current["version"]=shlex.split(section)[1]
        elif current is not None and section in ("dependencies:","optionalDependencies:") and line.startswith("    "):
            pair=shlex.split(line.strip())
            if len(pair)!=2:raise ValueError("Unexpected dependency declaration")
            current["dependencies"][pair[0]]=pair[1]
    return entries
def inspect(app):
    root=ROOT/app
    manifest=root/"package.json";lock=root/"yarn.lock"
    if not manifest.is_file() or not lock.is_file():return {"app":app,"status":"NO_YARN_LOCK"}
    j=json.loads(manifest.read_text());entries=parse(lock)
    root_deps={**j.get("dependencies",{}),**j.get("devDependencies",{}),**j.get("optionalDependencies",{})}
    parents={}
    for selector,item in entries.items():
        for name,version in item["dependencies"].items():
            target=name+"@"+version
            if target in entries:parents.setdefault(target,set()).add(selector)
    target=[x for x in entries if x.startswith("loader-utils@")]
    chains=[]
    for sel in target:
        queue=[(sel,[sel])]
        while queue:
            key,chain=queue.pop(0)
            if len(chain)>15:continue
            root_paths=[n+"@"+v for n,v in root_deps.items() if n+"@"+v==key]
            if root_paths:chains.append({"target":sel,"version":entries[sel].get("version"),"chain":list(reversed(chain))})
            for parent in sorted(parents.get(key,())):
                if parent not in chain:queue.append((parent,chain+[parent]))
            if len(queue)+len(chains)>10000:raise ValueError("Dependency graph too large")
    immediate=[{"selector":x,"version":entries[x].get("version"),"parents":[{"selector":p,"version":entries[p].get("version")} for p in sorted(parents.get(x,()))]} for x in target]
    installed=[]
    mods=root/"node_modules"
    if mods.is_dir():
        for p in mods.rglob("loader-utils/package.json"):
            if p.is_file() and p.resolve().is_relative_to(mods.resolve()):
                obj=json.loads(p.read_text())
                if obj.get("name")=="loader-utils":installed.append({"path":str(p.relative_to(root)),"version":obj.get("version")})
    return {"app":app,"lock_sha256":hashlib.sha256(lock.read_bytes()).hexdigest(),"manifest_sha256":hashlib.sha256(manifest.read_bytes()).hexdigest(),"root_dependency_count":len(root_deps),"selectors":immediate,"root_chains":chains,"installed_loader_utils":installed}
report={"classification":"EXACT_PUBLISHER_NODE_DEPENDENCY_GRAPH","apps":[inspect(x) for x in ("frappe","erpnext")],"release_authorized":False,"remediation":"NOT_RUN"}
(OUT/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
