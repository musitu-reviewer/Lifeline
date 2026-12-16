"""Nonprivileged stock runner capability diagnostic, not product acceptance."""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile

assert os.environ.get("GITHUB_ACTIONS") == "true"
assert os.environ.get("GITHUB_REPOSITORY") == "musitu-reviewer/Lifeline"
assert os.environ.get("GITHUB_REPOSITORY_ID") == "1498891738"
assert os.environ.get("GITHUB_REF") == "refs/heads/integration/hospitality-v4-github-20261216"
assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
assert os.getuid() != 0
def probe(args, timeout=30):
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return {"state":"TIMEOUT"}
    data = p.stderr.lower()
    markers = {"sandbox_unavailable":(b"no usable sandbox",b"namespace sandbox"),
               "permission_denied":(b"operation not permitted",b"permission denied"),
               "process_exited":(b"failed to start",b"fatal:")}
    return {"state":"PASS" if p.returncode == 0 else "FAIL",
            "exit":p.returncode,
            "categories":[k for k,v in markers.items() if any(s in data for s in v)],
            "expected_document":b"LIFELINE_STOCK_BROWSER_PROBE" in p.stdout}
with tempfile.TemporaryDirectory(prefix="lifeline-runner-probe-") as d:
    path = pathlib.Path(d)
    browser = next((shutil.which(n) for n in ("google-chrome","chromium","chromium-browser") if shutil.which(n)),None)
    if browser:
        result=probe([browser,"--headless=new","--no-first-run","--no-default-browser-check","--disable-background-networking","--user-data-dir="+str(path/"profile"),"--dump-dom","data:text/html,<title>LIFELINE_STOCK_BROWSER_PROBE</title>"])
        if result["state"]=="PASS" and not result.get("expected_document"):
            result["state"]="FAIL_DOCUMENT_NOT_VERIFIED"
        result["binary"]=pathlib.Path(browser).name
    else:
        result={"state":"NOT_AVAILABLE"}
    # Request only the namespace operation already allowed to this user by
    # the stock runner. Do not alter kernel, AppArmor, capabilities or sysctl.
    mount=probe(["unshare","--user","--map-root-user","--mount","--propagation","private","true"]) if shutil.which("unshare") else {"state":"NOT_AVAILABLE"}
    report={"classification":"STOCK_RUNNER_CAPABILITY_DIAGNOSTIC_ONLY","commit":os.environ["GITHUB_SHA"],"browser":result,"namespace_availability":mount,"actual_mount":"NOT_RUN","actual_native_application_browser":"NOT_RUN","security_policy_changed":False,"release_authorized":False}
    print(json.dumps(report,sort_keys=True))
