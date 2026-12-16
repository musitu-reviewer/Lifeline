"""Exact GitHub context guard for the recovered synthetic browser harness."""
import json,os,re

def validate(env):
    mode=env.get("LIFELINE_RUNTIME_MODE","publisher")
    if mode=="publisher":
        job="native_browser_acceptance"
    elif mode=="ubuntu-combined":
        if env.get("GITHUB_WORKFLOW")!="Hospitality V4 Ubuntu patched service image integration":
            raise ValueError("Exact combined image workflow required")
        job="exact_python_install"
    else:raise ValueError("Unknown browser runtime mode")
    required={"CI":"true","GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":"musitu-reviewer/Lifeline","GITHUB_REPOSITORY_ID":"1498891738","GITHUB_REF":"refs/heads/integration/hospitality-v4-github-20261216","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_JOB":job}
    if any(env.get(k)!=v for k,v in required.items()) or env.get("GITHUB_EVENT_NAME") not in ("push","workflow_dispatch"):
        raise ValueError("Unexpected synthetic browser qualification context")
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})",env.get("GITHUB_SHA","")) or any(not re.fullmatch(r"[1-9][0-9]*",env.get(k,"")) for k in ("GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT")):
        raise ValueError("Exact commit and run identity required")
    return {"classification":"SYNTHETIC_NATIVE_BROWSER_CONTEXT","commit":env["GITHUB_SHA"],"run_id":env["GITHUB_RUN_ID"],"attempt":env["GITHUB_RUN_ATTEMPT"],"runtime_mode":mode,"release_authorized":False}

if __name__=="__main__":
    print(json.dumps(validate(os.environ),sort_keys=True))
