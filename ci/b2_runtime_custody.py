"""Bounded synthetic Restic custody and source-free recovery on owner-selected B2."""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from b2_storage_preflight import BUCKET, admission, aws_call, endpoint_identity, require

CANARY="lifeline-custody-canary.json"
CLASS="SCOPED_ENCRYPTED_B2_CUSTODY_CANARY_NOT_RELEASE"
PREFIX="restic/v4"
def digest(data):
    return hashlib.sha256(data).hexdigest()

def restic_command(env,*args,timeout=180,read_only=False):
    require(args and args[0] in ("init","cat","backup","restore","snapshots"),"Unexpected Restic operation")
    if read_only:require(args[0] in ("cat","restore","snapshots"),"Read-only recovery cannot modify snapshots")
    options=["--no-cache"]
    if read_only:options.append("--no-lock")
    if env["RESTIC_REPOSITORY"].startswith("s3:"):
        options+=["-o","s3.region="+env["AWS_DEFAULT_REGION"]]
    try:
        r=subprocess.run(["restic",*options,*args],env=env,stdin=subprocess.DEVNULL,
                         capture_output=True,timeout=timeout)
    except (OSError,subprocess.TimeoutExpired):
        raise ValueError("Restic operation unavailable: "+args[0]) from None
    require(r.returncode==0,"Restic operation refused: "+args[0])
    if args[0]=="backup" and "--json" in args:
        # Backup progress may exceed the ordinary metadata response bound
        # even when the snapshot was committed successfully. Consume only
        # the unique bounded summary; never print progress or secret output.
        summary=None
        for line in r.stdout.splitlines():
            require(len(line)<=1024*1024,"Restic JSON record exceeds bound")
            try:row=json.loads(line)
            except (ValueError,UnicodeError):raise ValueError("Invalid Restic backup JSON") from None
            require(isinstance(row,dict),"Invalid Restic backup record")
            if row.get("message_type")=="summary":
                require(summary is None,"Ambiguous Restic backup summary")
                summary=row
        require(summary is not None and isinstance(summary.get("snapshot_id"),str) and re.fullmatch("[0-9a-f]{64}",summary["snapshot_id"]),"Successful Restic snapshot identity absent")
        return json.dumps(summary,separators=(",",":")).encode()+b"\n"
    require(len(r.stdout)<=1024*1024,"Restic response exceeds bound")
    return r.stdout

def backup_canary(command):
    command("cat","config")
    with tempfile.TemporaryDirectory(prefix="lifeline-custody-") as d:
        payload=pathlib.Path(d)/CANARY
        raw=json.dumps({"classification":"SYNTHETIC_NONCUSTOMER_CANARY","nonce":os.urandom(32).hex()},sort_keys=True).encode()
        payload.write_bytes(raw);payload.chmod(0o600)
        rows=[r for r in map(json.loads,command("backup","--json","--tag","lifeline-custody-canary","--",str(payload)).splitlines()) if r.get("message_type")=="summary"]
        require(len(rows)==1,"Canary backup summary absent")
        snap=rows[0].get("snapshot_id")
        require(isinstance(snap,str) and re.fullmatch("[0-9a-f]{64}",snap),"Canary snapshot identity absent")
        return {"classification":CLASS,"snapshot_id":snap,"payload_sha256":digest(raw),
                "payload_bytes":len(raw),"encrypted_backup":"PASS","release_authorized":False}

def restore_canary(command,receipt):
    require(receipt.get("classification")==CLASS and receipt.get("encrypted_backup")=="PASS" and receipt.get("release_authorized") is False,"Invalid canary receipt")
    snap=receipt.get("snapshot_id");sha=receipt.get("payload_sha256");size=receipt.get("payload_bytes")
    require(isinstance(snap,str) and re.fullmatch("[0-9a-f]{64}",snap) and isinstance(sha,str) and re.fullmatch("[0-9a-f]{64}",sha) and type(size) is int and 0<size<=1024,"Invalid canary identity")
    with tempfile.TemporaryDirectory(prefix="lifeline-custody-restore-") as d:
        root=pathlib.Path(d)
        command("restore",snap,"--target",d,"--verify")
        files=[]
        for p in root.rglob("*"):
            require(not p.is_symlink(),"Unexpected recovery link")
            if p.is_dir():continue
            require(p.is_file(),"Unexpected recovery object")
            files.append(p)
        require(len(files)==1 and files[0].name==CANARY and files[0].stat().st_size==size,"Recovered canary differs")
        require(digest(files[0].read_bytes())==sha,"Recovered canary digest differs")
    return {"classification":"SCOPED_ENCRYPTED_CUSTODY_CANARY_RESTORE_NOT_RELEASE","snapshot_id":snap,
            "payload_sha256":sha,"payload_bytes":size,"authenticated_restore":"PASS","source_inputs_required":False,"release_authorized":False}

def remote_command(timeout=180,read_only=False):
    url,region=endpoint_identity(os.environ["B2_S3_ENDPOINT"])
    require(all(os.environ.get(n) for n in ("B2_KEY_ID","B2_APPLICATION_KEY","RESTIC_PASSWORD")),"Backup environment secrets unavailable")
    env={"PATH":os.environ["PATH"],"HOME":os.environ["HOME"],"AWS_ACCESS_KEY_ID":os.environ["B2_KEY_ID"],
         "AWS_SECRET_ACCESS_KEY":os.environ["B2_APPLICATION_KEY"],"RESTIC_PASSWORD":os.environ["RESTIC_PASSWORD"],
         "AWS_DEFAULT_REGION":region,"AWS_EC2_METADATA_DISABLED":"true",
         "RESTIC_REPOSITORY":"s3:"+url+"/"+BUCKET+"/"+PREFIX}
    return lambda *args:restic_command(env,*args,timeout=timeout,read_only=read_only)

def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="musitu-reviewer/Lifeline" and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_REF")=="refs/heads/qualification/phase1-b2-storage-preflight-20261218" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Unexpected custody runner")
    require(len(sys.argv)==2 and sys.argv[1] in ("backup-canary","restore-canary"),"Exact canary operation required")
    state=admission(os.environ["B2_S3_ENDPOINT"],aws_call)
    command=remote_command()
    if sys.argv[1]=="backup-canary":
        # Never initialize over a nonempty bucket or reset an existing repository.
        if state["object_versions"]==0:
            command("init")
        else:
            command("cat","config")
        receipt=backup_canary(command)
        restore_canary(command,receipt)
        pathlib.Path("b2-canary-evidence").mkdir(mode=0o700)
        pathlib.Path("b2-canary-evidence/receipt.json").write_text(json.dumps(receipt,sort_keys=True)+"\n")
        print(json.dumps(receipt,sort_keys=True))
    else:
        p=pathlib.Path("b2-canary-evidence/receipt.json")
        require(p.is_file() and not p.is_symlink() and p.stat().st_size<=4096,"Canary receipt absent")
        print(json.dumps(restore_canary(command,json.loads(p.read_text())),sort_keys=True))

if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,OSError,TypeError):
        e=sys.exc_info()[1]
        print(str(e) if type(e) is ValueError else "Encrypted custody refused",file=sys.stderr)
        raise SystemExit(1)
