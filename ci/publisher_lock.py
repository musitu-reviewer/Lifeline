"""Recover exact installed distribution versions and public dependency declarations.
No application startup, private URL output, source-code export or release decision.
"""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import sys
import urllib.parse

BENCH=Path("/home/frappe/frappe-bench")
OUT=Path("publisher-lock")
def canonical(name): return re.sub(r"[-_.]+","-",name).lower()

def main():
    OUT.mkdir(exist_ok=True)
    packages={}
    for d in importlib.metadata.distributions():
        name=d.metadata.get("Name")
        if not name: raise ValueError("Installed distribution has no name")
        key=canonical(name)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*",key): raise ValueError("Invalid installed distribution name")
        version=d.version
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.!+_-]*",version): raise ValueError("Unexpected package version syntax")
        origin="REGISTRY_OR_UNKNOWN"
        direct=d.read_text("direct_url.json")
        if key in {"frappe","erpnext"}:
            origin="PUBLISHER_APPLICATION_SOURCE_REQUIRED"
        elif direct:
            parsed=json.loads(direct)
            scheme=urllib.parse.urlsplit(parsed.get("url","")).scheme
            origin="DIRECT_REFERENCE_REQUIRES_PROVENANCE_REVIEW"
            if scheme=="file": origin="LOCAL_REFERENCE_REQUIRES_SOURCE_RECOVERY"
        row={"name":key,"version":version,"origin":origin}
        if key in packages and packages[key]!=row: raise ValueError("Conflicting installed package metadata")
        packages[key]=row
    if not {"frappe","erpnext"}.issubset(packages): raise ValueError("Missing native publisher distributions")
    declarations=[]
    lock_entries=[]
    for app in ("frappe","erpnext"):
        root=(BENCH/"apps"/app).resolve()
        if root.parent!=(BENCH/"apps").resolve(): raise ValueError("Unexpected app root")
        for filename in ("pyproject.toml","package.json","yarn.lock","requirements.txt","uv.lock"):
            p=root/filename
            if not p.exists(): continue
            if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=16*1024*1024: raise ValueError("Invalid dependency declaration")
            raw=p.read_bytes()
            if re.search(rb'https?://[^\s/@]+:[^\s/@]+@',raw) or re.search(rb'(?i)(?:_authToken|_auth)\s*[:=]',raw): raise ValueError("Potential credential in declaration")
            dest=OUT/app/filename;dest.parent.mkdir(exist_ok=True);dest.write_bytes(raw)
            declarations.append({"app":app,"file":filename,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)})
            if filename=="yarn.lock":
                current=None
                for line in raw.decode("utf-8").splitlines():
                    if line and not line[0].isspace() and not line.startswith("#"):
                        current=line.rstrip(":")
                    elif current and "loader-utils@" in current and line.strip().startswith("version "):
                        lock_entries.append({"app":app,"selector":current,"version":line.strip().split(" ",1)[1].strip('"')})
    rows=sorted(packages.values(),key=lambda x:x["name"])
    report={"classification":"EXACT_PUBLISHER_INSTALLED_VERSION_LOCK_NOT_ARTIFACT_IDENTITY","python":sys.version,"packages":rows,"declarations":declarations,"loader_utils_lock_entries":lock_entries,"release_authorized":False}
    (OUT/"lock.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"classification":report["classification"],"package_count":len(rows),"python":report["python"],"nonregistry":[x for x in rows if x["origin"]!="REGISTRY_OR_UNKNOWN"],"declarations":declarations,"loader_utils_lock_entries":lock_entries},indent=2))

if __name__=="__main__": main()
