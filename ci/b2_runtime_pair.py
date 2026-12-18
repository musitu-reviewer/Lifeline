"""Encrypted runtime pair backup; restore requires no source image or original files."""
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import zipfile
from archive_handoff import private_directory
from b2_runtime_custody import remote_command
from b2_storage_preflight import admission,aws_call,require
from stage_delivery_candidate import stage,NAMES
from verify_delivery_image_archive import verify_stream

CLASS="SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_NOT_RELEASE"
MAX_PACKAGE=5750000000
MAX_BUCKET=6000000000
HASH=re.compile(r"[0-9a-f]{64}")
IMAGE=re.compile(r"sha256:[0-9a-f]{64}")

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def retain_pair(command,source,scratch,stored_bytes=0):
    source=private_directory(source)
    require(set(p.name for p in source.iterdir())==set(NAMES),"Unexpected private handoff contents")
    require(all(p.is_file() and not p.is_symlink() and p.stat().st_mode & 0o077==0 for p in source.iterdir()),"Private archive permissions required")
    require(type(stored_bytes) is int and stored_bytes>=0,"Invalid storage inventory")
    require(sum(p.stat().st_size for p in source.iterdir())<=MAX_PACKAGE,"Archive pair exceeds bounded initial retention")
    scratch=pathlib.Path(scratch)
    require(scratch.parent.resolve()!=source and not scratch.resolve().is_relative_to(source),"Scratch must be separate")
    scratch.mkdir(mode=0o700)
    try:
        package=scratch/"internal-pair.zip"
        manifest=stage(source,package)
        size=package.stat().st_size
        require(0<size<=MAX_PACKAGE and stored_bytes+size<=MAX_BUCKET,"Bucket-local initial retention ceiling exceeded")
        sha=digest(package)
        command("cat","config")
        rows=[r for r in map(json.loads,command("backup","--json","--tag","lifeline-runtime-pair","--",str(package)).splitlines()) if r.get("message_type")=="summary"]
        require(len(rows)==1,"Runtime backup summary absent")
        snap=rows[0].get("snapshot_id")
        require(isinstance(snap,str) and HASH.fullmatch(snap),"Snapshot identity absent")
        return {"classification":CLASS,"snapshot_id":snap,"package_sha256":sha,"package_bytes":size,
                "app_image_id":manifest["app_image_id"],"model_image_id":manifest["model_image_id"],
                "archive_files":{name:manifest["files"][name] for name in NAMES[:2]},
                "encrypted_backup":"PASS","remote_archive_readback":"NOT_RUN",
                "release_authorized":False}
    finally:
        # Delete only the file created by this invocation, never source images.
        p=scratch/"internal-pair.zip"
        if p.exists():p.unlink()
        scratch.rmdir()

def recover_pair(command,receipt,target):
    target=private_directory(target)
    require(not any(target.iterdir()),"Recovery directory must be empty")
    require(receipt.get("classification")==CLASS and receipt.get("encrypted_backup")=="PASS" and receipt.get("release_authorized") is False,"Unexpected runtime receipt")
    snap=receipt.get("snapshot_id");sha=receipt.get("package_sha256");size=receipt.get("package_bytes")
    images=[receipt.get("app_image_id"),receipt.get("model_image_id")]
    require(isinstance(snap,str) and HASH.fullmatch(snap) and isinstance(sha,str) and HASH.fullmatch(sha) and type(size) is int and 0<size<=MAX_PACKAGE and all(isinstance(i,str) and IMAGE.fullmatch(i) for i in images) and images[0]!=images[1],"Invalid runtime receipt identity")
    with tempfile.TemporaryDirectory(prefix=".runtime-restore-",dir=target) as d:
        command("restore",snap,"--target",d,"--verify")
        files=[]
        for p in pathlib.Path(d).rglob("*"):
            require(not p.is_symlink(),"Unexpected linked recovery object")
            if p.is_dir():continue
            require(p.is_file(),"Unexpected recovery object")
            files.append(p)
            require(len(files)<=1,"Unexpected snapshot payload")
        require(len(files)==1 and files[0].name=="internal-pair.zip","Expected runtime package absent")
        p=files[0]
        require(p.stat().st_size==size and digest(p)==sha,"Recovered package identity differs")
        with zipfile.ZipFile(p) as z:
            require(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(NAMES)|{"candidate-manifest.json"},"Unexpected package members")
            require(z.getinfo("candidate-manifest.json").file_size<=65536,"Package manifest exceeds bound")
            m=json.loads(z.read("candidate-manifest.json"))
            require(m.get("classification")=="INTERNAL_CANDIDATE_NOT_FOR_DISTRIBUTION" and m.get("release_authorized") is False and m.get("redistribution_authorized") is False and [m.get("app_image_id"),m.get("model_image_id")]==images,"Recovered manifest differs")
            records=m.get("files")
            require(isinstance(records,dict) and set(records)==set(NAMES) and {n:records[n] for n in NAMES[:2]}==receipt.get("archive_files"),"Recovered member identities differ")
            for n in NAMES:
                r=records[n]
                require(type(r.get("bytes")) is int and r["bytes"]>0 and r["bytes"]==z.getinfo(n).file_size,"Recovered member size differs")
                with z.open(n) as f:require(hashlib.file_digest(f,"sha256").hexdigest()==r.get("sha256"),"Recovered member digest differs")
            for n,i in zip(NAMES[:2],images,strict=True):
                with z.open(n) as f:verify_stream(f,i)
        p.chmod(0o600)
        with p.open("rb") as f:os.fsync(f.fileno())
        os.link(p,target/"internal-pair.zip")
        fd=os.open(target,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    return {"classification":"SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_RESTORED_NOT_RELEASE","snapshot_id":snap,"package_sha256":sha,"package_bytes":size,
            "app_image_id":images[0],"model_image_id":images[1],"archive_identity":"PASS","source_inputs_required":False,"runtime_reimport":"NOT_RUN","release_authorized":False}

def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="musitu-reviewer/Lifeline" and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_REF")=="refs/heads/integration/hospitality-v4-github-20261216" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 Ubuntu patched service image integration","Unexpected full-pair custody context")
    require(len(sys.argv)==4 and sys.argv[1] in ("retain","recover"),"Exact retention operation required")
    command=remote_command(timeout=5400)
    if sys.argv[1]=="retain":
        require(os.environ.get("GITHUB_JOB")=="exact_python_install","Unexpected retention job")
        source=private_directory(sys.argv[2])
        report=json.loads((source/"runtime-package-rehearsal.json").read_text())
        require(report.get("source_commit")==os.environ.get("GITHUB_SHA"),"Handoff source commit differs")
        state=admission(os.environ["B2_S3_ENDPOINT"],aws_call)
        # First-pair retention only. No automatic subsequent full-pair upload.
        require(state["stored_version_bytes"]<=10000000,"Initial repository not empty except bounded canary")
        receipt=retain_pair(command,source,pathlib.Path(sys.argv[3]),state["stored_version_bytes"])
        receipt.update(source_commit=os.environ["GITHUB_SHA"],source_run=os.environ["GITHUB_RUN_ID"])
        print(json.dumps(receipt,sort_keys=True))
    else:
        require(os.environ.get("GITHUB_JOB")=="b2_independent_restore","Unexpected independent restore job")
        p=pathlib.Path(sys.argv[2])
        require(p.is_file() and not p.is_symlink() and p.stat().st_size<=65536,"Runtime receipt absent")
        receipt=json.loads(p.read_text())
        require(receipt.get("source_commit")==os.environ.get("GITHUB_SHA") and receipt.get("source_run")==os.environ.get("GITHUB_RUN_ID"),"Runtime receipt not from this exact source run")
        print(json.dumps(recover_pair(command,receipt,sys.argv[3]),sort_keys=True))

if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,OSError,TypeError,zipfile.BadZipFile):
        e=sys.exc_info()[1]
        print(str(e) if type(e) is ValueError else "Runtime custody refused",file=sys.stderr)
        raise SystemExit(1)
