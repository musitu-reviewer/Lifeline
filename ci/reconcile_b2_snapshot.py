"""Read-only reconciliation after successful backup command but lost summary.

Authenticate the existing snapshot and bind every recovered byte to the
independently preserved exact-image acceptance report. Never write a backup.
"""
import hashlib,json,os,pathlib,re,sys,tempfile,zipfile
from archive_handoff import private_directory
from b2_runtime_custody import remote_command
from b2_runtime_pair import CLASS,MAX_PACKAGE,HASH,IMAGE,digest
from b2_storage_preflight import require
from stage_delivery_candidate import NAMES
from verify_delivery_image_archive import verify_stream

def reconcile(command,report_bytes,target,source_run):
    target=private_directory(target)
    require(not any(target.iterdir()),"Restore destination must be empty")
    require(type(report_bytes) is bytes and 0<len(report_bytes)<=65536,"Invalid prior report")
    report=json.loads(report_bytes)
    require(report["classification"]=="SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE" and report["release_authorized"] is False,"Unexpected report scope")
    images=[report["image_id"],report["model_image_id"]]
    require(all(isinstance(i,str) and IMAGE.fullmatch(i) for i in images) and images[0]!=images[1],"Invalid accepted images")
    rows=json.loads(command("snapshots","--tag","lifeline-runtime-pair","--json"))
    require(isinstance(rows,list) and len(rows)==1,"Expected exactly one retained runtime snapshot; no automatic selection or reupload")
    row=rows[0];snap=row.get("id");paths=row.get("paths")
    require(isinstance(snap,str) and HASH.fullmatch(snap) and row.get("tags")==["lifeline-runtime-pair"] and isinstance(paths,list) and len(paths)==1 and pathlib.PurePosixPath(paths[0]).name=="internal-pair.zip","Unexpected retained snapshot inventory")
    with tempfile.TemporaryDirectory(prefix=".reconcile-",dir=target) as d:
        command("restore",snap,"--target",d,"--verify")
        files=[]
        for p in pathlib.Path(d).rglob("*"):
            require(not p.is_symlink(),"Unexpected linked recovery object")
            if p.is_dir():continue
            require(p.is_file() and not files,"Unexpected restored file")
            files.append(p)
        require(len(files)==1 and files[0].name=="internal-pair.zip","Missing runtime package")
        package=files[0];size=package.stat().st_size
        require(0<size<=MAX_PACKAGE,"Restored package exceeds initial bound")
        with zipfile.ZipFile(package) as z:
            require(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(NAMES)|{"candidate-manifest.json"},"Unexpected package contents")
            require(z.getinfo("candidate-manifest.json").file_size<=65536 and z.getinfo(NAMES[4]).file_size==len(report_bytes),"Invalid package metadata size")
            require(z.read(NAMES[4])==report_bytes,"Restored report is not the independently preserved acceptance report")
            m=json.loads(z.read("candidate-manifest.json"))
            require(m.get("classification")=="INTERNAL_CANDIDATE_NOT_FOR_DISTRIBUTION" and m.get("release_authorized") is False and m.get("redistribution_authorized") is False and [m.get("app_image_id"),m.get("model_image_id")]==images,"Unexpected manifest scope or image")
            records=m.get("files")
            require(isinstance(records,dict) and set(records)==set(NAMES),"Unexpected member inventory")
            expected={NAMES[0]:(report["archive_sha256"],report["archive_bytes"]),NAMES[1]:(report["model_archive_sha256"],report["model_archive_bytes"]),NAMES[3]:(report["accepted_evidence_manifest_sha256"],None),NAMES[4]:(hashlib.sha256(report_bytes).hexdigest(),len(report_bytes))}
            for n in NAMES:
                r=records[n]
                require(type(r.get("bytes")) is int and r["bytes"]>0 and r["bytes"]==z.getinfo(n).file_size and isinstance(r.get("sha256"),str) and HASH.fullmatch(r["sha256"]),"Invalid member identity")
                if n in expected:
                    h,b=expected[n];require(r["sha256"]==h and (b is None or r["bytes"]==b),"Member not bound to accepted runtime")
                with z.open(n) as f:require(hashlib.file_digest(f,"sha256").hexdigest()==r["sha256"],"Restored member digest differs")
            for n,image in zip(NAMES[:2],images,strict=True):
                with z.open(n) as f:verify_stream(f,image)
        sha=digest(package)
        receipt={"classification":CLASS,"snapshot_id":snap,"package_sha256":sha,"package_bytes":size,"app_image_id":images[0],"model_image_id":images[1],"archive_files":{n:records[n] for n in NAMES[:2]},"source_commit":report.get("source_commit"),"source_run":source_run,"encrypted_backup":"PASS","remote_archive_readback":"PASS","receipt_reconstructed_from_authenticated_snapshot":True,"release_authorized":False}
        recovery={"classification":"SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_RESTORED_NOT_RELEASE",**{k:receipt[k] for k in ("snapshot_id","package_sha256","package_bytes","app_image_id","model_image_id")},"archive_identity":"PASS","source_inputs_required":False,"runtime_reimport":"NOT_RUN","release_authorized":False}
        package.chmod(0o600)
        with package.open("rb") as f:os.fsync(f.fileno())
        os.link(package,target/"internal-pair.zip")
    return receipt,recovery

def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="musitu-reviewer/Lifeline" and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_REF")=="refs/heads/qualification/phase1-b2-existing-snapshot-recovery-20261218" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("GITHUB_JOB")=="recover_existing","Unexpected snapshot reconciliation context")
    require(len(sys.argv)==4,"Expected report, private recovery directory and metadata directory")
    report=pathlib.Path(sys.argv[1]).read_bytes()
    require(hashlib.sha256(report).hexdigest()=="96a46ea5d297b35b09ce4524366e77454e353c3f97a80e16b68243f83363062d","Prior acceptance evidence differs")
    require(json.loads(report)["source_commit"]=="19c495b8e5c788cd81bd2991dad1ff936eab44e827abc60c905df1954e327970","Prior source differs")
    receipt,recovery=reconcile(remote_command(timeout=5400,read_only=True),report,sys.argv[2],"50294160897")
    out=pathlib.Path(sys.argv[3]);out.mkdir(mode=0o700)
    (out/"b2-runtime-retention.json").write_text(json.dumps(receipt,sort_keys=True)+"\n")
    (out/"authenticated-restore.json").write_text(json.dumps(recovery,sort_keys=True)+"\n")
    (out/"runtime-package-rehearsal.json").write_bytes(report)
    print(json.dumps(receipt,sort_keys=True));print(json.dumps(recovery,sort_keys=True))
if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,OSError,TypeError,zipfile.BadZipFile):
        e=sys.exc_info()[1]
        print(str(e) if type(e) is ValueError else "Existing snapshot reconciliation refused",file=sys.stderr)
        raise SystemExit(1)
