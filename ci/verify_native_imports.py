"""Read-only source identity check for the installed synthetic application."""
import hashlib
import importlib
import json
import pathlib
import sys
import os

source=pathlib.Path(sys.argv[1]).resolve()
expected=pathlib.Path("/home/frappe/frappe-bench")
if os.environ.get("LIFELINE_RUNTIME_MODE")=="ubuntu-combined":
    # Same guarded qualification context as the caller.
    assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_JOB")=="exact_python_install" and os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 Ubuntu patched service image integration"
    expected=pathlib.Path("/work/bench")
assert source == expected/"apps/lifeline_hospitality/lifeline_hospitality"
modules=("api","accounting","shifts","command_claim","finance_guard","qualification","tariff","tari","offline_intent")
results={}
for name in modules:
    mod=importlib.import_module("lifeline_hospitality."+name)
    installed=pathlib.Path(mod.__file__).resolve()
    original=source/(name+".py")
    expected=hashlib.sha256(original.read_bytes()).hexdigest()
    observed=hashlib.sha256(installed.read_bytes()).hexdigest()
    if observed!=expected:
        raise ValueError("Installed module differs from checked-out source: "+name)
    results[name]=observed
print(json.dumps({"classification":"NATIVE_INSTALLED_SOURCE_IDENTITY","verified_modules":results,"release_authorized":False},sort_keys=True))
