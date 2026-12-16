"""Read-only source identity check for the installed synthetic application."""
import hashlib
import importlib
import json
import pathlib
import sys

source=pathlib.Path(sys.argv[1]).resolve()
assert source == pathlib.Path("/home/frappe/frappe-bench/apps/lifeline_hospitality/lifeline_hospitality")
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
