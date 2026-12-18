"""Stage the exact target locally; read the already retained prior remotely."""
import hashlib,json,os,pathlib,secrets,shutil,subprocess,sys
from archive_handoff import private_directory
from b2_runtime_custody import remote_command
from b2_runtime_pair import recover_pair
from full_runtime_rollback_gate import qualify,require
from retain_runtime_pair import retain,recover

def local(source,work,out):
    source=private_directory(source);work=private_directory(work)
    report=json.loads((source/"runtime-package-rehearsal.json").read_text())
    require(report["source_commit"]==os.environ["GITHUB_SHA"],"Target source differs")
    size=sum(p.stat().st_size for p in source.iterdir())
    require(shutil.disk_usage(work).free>=2*size+1024**3,"Insufficient disposable target disk")
    repo=work/"repo";keys=work/"keys";target=work/"restore"
    for p in (repo,keys,target):p.mkdir(mode=0o700)
    key=keys/"password";key.write_text(secrets.token_hex(32));key.chmod(0o600)
    env={"PATH":os.environ["PATH"],"HOME":str(work),"RESTIC_PASSWORD_FILE":str(key),"RESTIC_REPOSITORY":str(repo)}
    subprocess.run(["restic","init"],env=env,check=True,capture_output=True,timeout=120)
    receipt=retain(source,repo,key)
    receipt.update(source_commit=os.environ["GITHUB_SHA"],source_run=os.environ["GITHUB_RUN_ID"])
    # Original handoff remains intact until first authenticated readback.
    # Remove only the explicitly guarded, disposable original archive directory.
    shutil.rmtree(source)
    result=recover(repo,key,receipt,target/"internal-pair.zip")
    qualify(receipt,report,result,allow_local=True)
    for name,value in (("local-target-retention.json",receipt),("local-target-recovery.json",result)):
        (out/name).write_text(json.dumps(value,sort_keys=True)+"\n")
    print(json.dumps({"classification":"SCOPED_LOCAL_TARGET_CUSTODY_NOT_RELEASE","authenticated_readback":"PASS","offsite_upload":False,"release_authorized":False}))
def remote(source,target,out):
    source=pathlib.Path(source);target=private_directory(target)
    p=source/"runtime-package-rehearsal.json";data=p.read_bytes()
    require(hashlib.sha256(data).hexdigest()=="96a46ea5d297b35b09ce4524366e77454e353c3f97a80e16b68243f83363062d","Prior acceptance differs")
    report=json.loads(data);receipt=json.loads((source/"b2-runtime-retention.json").read_text());prior=json.loads((source/"authenticated-restore.json").read_text())
    require(receipt["source_run"]=="50294160897" and receipt["source_commit"]=="19c495b8e5c788cd81bd2991dad1ff936eab44e827abc60c905df1954e327970","Prior retention identity differs")
    qualify(receipt,report,prior)
    result=recover_pair(remote_command(timeout=5400,read_only=True),receipt,target)
    qualify(receipt,report,result)
    (out/"prior-runtime-restore.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="musitu-reviewer/Lifeline" and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_REF")=="refs/heads/integration/hospitality-v4-github-20261216" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("GITHUB_JOB")=="exact_python_install" and os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 Ubuntu patched service image integration" and os.environ.get("LIFELINE_ROLLBACK")=="true" and os.environ.get("LIFELINE_RETAIN_B2")=="false","Unexpected transition preparation context")
    require(len(sys.argv)==5 and sys.argv[1] in ("local","remote"),"Exact transition operation required")
    out=pathlib.Path(sys.argv[4]).resolve()
    require(out==pathlib.Path.cwd()/"python-integration-evidence","Exact metadata output required")
    scratch=private_directory(sys.argv[3])
    require(scratch.parent==pathlib.Path(os.environ["RUNNER_TEMP"]).resolve(),"Disposable runner scratch required")
    if sys.argv[1]=="local":
        source=private_directory(sys.argv[2])
        require(source.parent==scratch.parent and source.name.startswith("lifeline-runtime-handoff.") and scratch.name.startswith("lifeline-local-target."),"Unexpected local archive path")
        local(source,scratch,out)
    else:
        require(pathlib.Path(sys.argv[2]).resolve()==pathlib.Path.cwd()/"rollback-baseline-evidence" and scratch.name.startswith("lifeline-rollback-prior."),"Unexpected remote recovery path")
        remote(sys.argv[2],scratch,out)
