"""Capture publisher dependency declarations and installed versions for recovery.
No environment variables, live data, private package URLs or application credentials.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys

DECLARATIONS=("pyproject.toml","requirements.txt","package.json","yarn.lock","package-lock.json","pnpm-lock.yaml","uv.lock","LICENSE","license.txt","LICENSE.md")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bench",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if os.environ.get("GITHUB_ACTIONS")=="true":
        from github_qualification_context import validate, validate_voice, VOICE_WORKFLOW, validate_guest_bound_probe, GUEST_BOUND_WORKFLOW
        if os.environ.get("GITHUB_WORKFLOW")==VOICE_WORKFLOW:
            validate_voice(os.environ)
        elif os.environ.get("GITHUB_WORKFLOW")==GUEST_BOUND_WORKFLOW:
            validate_guest_bound_probe(os.environ)
        else:
            validate(os.environ,"native_erpnext_baseline")
    elif os.environ.get("CI")!="true" or os.environ.get("CI_PROJECT_ID")!="90373863":
        raise ValueError("Authorized disposable runner required")
    bench=args.bench.resolve();out=args.out.resolve()
    if bench!=Path("/home/frappe/frappe-bench") or out.name!="publisher-inventory":
        raise ValueError("Exact publisher bench and evidence path required")
    out.mkdir(parents=True,exist_ok=True)
    distributions=sorted(({"name":d.metadata["Name"],"version":d.version} for d in importlib.metadata.distributions() if d.metadata.get("Name")),key=lambda d:(d["name"].casefold(),d["version"]))
    if not distributions: raise ValueError("Missing installed Python inventory")
    declarations=[]
    for app in ("frappe","erpnext"):
        root=(bench/"apps"/app).resolve()
        if root.parent!=(bench/"apps").resolve() or not root.is_dir():
            raise ValueError("Unexpected publisher application root")
        for name in DECLARATIONS:
            source=root/name
            if not source.exists(): continue
            if not source.is_file() or source.is_symlink() or not 0<source.stat().st_size<=16*1024*1024:
                raise ValueError("Unsupported dependency declaration")
            raw=source.read_bytes()
            # Avoid collecting credential-bearing package declarations.
            import re
            if re.search(rb'https?://[^\s/@]+:[^\s/@]+@',raw) or re.search(rb'(?i)(?:_authToken|_auth)\s*[:=]',raw):
                raise ValueError("Potential credential in publisher dependency declaration")
            dest=out/app/name;dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(raw)
            declarations.append({"app":app,"file":name,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()})
        if not any(d["app"]==app and d["file"]=="pyproject.toml" for d in declarations):
            raise ValueError("Missing publisher Python declaration")
    report={"classification":"HISTORICAL_PUBLISHER_RUNTIME_DEPENDENCY_RECOVERY","python":sys.version,"python_packages":distributions,"declarations":declarations,"security_scan":"NOT_RUN","ubuntu_portability":"NOT_ESTABLISHED","redistribution_approval":"NOT_GRANTED","release_authorized":False}
    (out/"inventory.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"python_packages":len(distributions),"publisher_declarations":len(declarations),"classification":report["classification"]}))

if __name__=="__main__":main()
