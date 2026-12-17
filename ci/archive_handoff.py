"""Private, explicit, local handoff of exact accepted rehearsal archive bytes.

No network, upload, key handling, or release authorization. A handoff
directory is staging only until the independent rehearsal receipt passes.
"""
import hashlib
import json
import os
import pathlib
import re
import stat
import sys
import tempfile
from verify_delivery_image_archive import verify_stream

ARCHIVES={'runtime-image.tar.gz','tari-image.tar.gz'}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def private_directory(path):
    p=pathlib.Path(path)
    require(p.is_absolute() and p.is_dir() and not p.is_symlink() and p.resolve()==p,'Explicit canonical local private directory required')
    s=p.stat()
    require(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700,'Private handoff requires owner-only directory')
    return p

def copy_archive(source,target,expected_sha,expected_size,image):
    source=pathlib.Path(source)
    target=private_directory(target)
    require(source.name in ARCHIVES and source.is_file() and not source.is_symlink(),'Unexpected archive source')
    require(isinstance(expected_sha,str) and re.fullmatch('[0-9a-f]{64}',expected_sha) and type(expected_size) is int and expected_size>0,'Invalid expected archive identity')
    destination=target/source.name
    require(not destination.exists() and not destination.is_symlink(),'Archive destination already exists')
    fd,tmp=tempfile.mkstemp(prefix='.archive-pending-',dir=target)
    try:
        h=hashlib.sha256();n=0
        with os.fdopen(fd,'wb') as out,source.open('rb') as inp:
            while chunk:=inp.read(1024*1024):
                n+=len(chunk)
                require(n<=expected_size,'Archive exceeds expected size')
                out.write(chunk);h.update(chunk)
            out.flush();os.fsync(out.fileno())
        require(n==expected_size and h.hexdigest()==expected_sha,'Archive handoff byte identity differs')
        with open(tmp,'rb') as inp: verify_stream(inp,image)
        try: os.link(tmp,destination)
        except FileExistsError: raise ValueError('Archive destination already exists') from None
        # Persist the directory entry before the calling rehearsal removes scratch.
        dirfd=os.open(target,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(dirfd)
        finally: os.close(dirfd)
        return {'classification':'SCOPED_PRIVATE_ARCHIVE_HANDOFF_NOT_RELEASE','name':source.name,'sha256':expected_sha,'bytes':expected_size,'image_id':image,'local_copy':'PASS','permanent_retention':'NOT_ESTABLISHED','release_authorized':False}
    finally:
        os.unlink(tmp)

def complete(target,evidence):
    """Finalize only after all current and restored image gates succeeded."""
    target=private_directory(target)
    evidence=pathlib.Path(evidence)
    require({p.name for p in target.iterdir()}==ARCHIVES,'Expected exactly two staged archives')
    report_path=evidence/'runtime-package-rehearsal.json'
    manifest_path=evidence/'accepted-evidence-SHA256SUMS'
    report_bytes=report_path.read_bytes()
    manifest_bytes=manifest_path.read_bytes()
    report=json.loads(report_bytes)
    require(report.get('classification')=='SCOPED_EXACT_RUNTIME_ARCHIVE_REIMPORT_NOT_RELEASE' and report.get('release_authorized') is False and report.get('distribution_rights')=='REVIEW_REQUIRED','Unexpected rehearsal scope')
    require(report.get('archive_config_and_layer_identity')=='PASS' and report.get('same_daemon_reimport')=='PASS' and report.get('original_image_registration_absent_before_load') is True,'Archive rehearsal incomplete')
    require(all(report.get(k)=='PASS' for k in ('archive_integrity','model_payload_readback','model_offline_inference','fresh_synthetic_native_installation','reimport_database_restore','reimport_attachment_restore','reimport_financial_print','reimport_banking','reimport_scheduler_lifecycle','reimport_browser','reimport_flow_daemon','reimport_tari_gateway','offline_nonroot_smoke')) and type(report.get('reimport_financial_requests')) is int and report['reimport_financial_requests']==400,'Restored runtime acceptance incomplete')
    require(all(report.get(k)=='PASS_SCOPED_EXACT_PAIR' for k in ('reimport_flow_local_sessions','reimport_native_flow_site','reimport_tari_speech')),'Restored AI acceptance incomplete')
    require(hashlib.sha256(manifest_bytes).hexdigest()==report.get('accepted_evidence_manifest_sha256'),'Accepted evidence manifest differs')
    for filename,hkey,skey,ikey in (('runtime-image.tar.gz','archive_sha256','archive_bytes','image_id'),('tari-image.tar.gz','model_archive_sha256','model_archive_bytes','model_image_id')):
        p=target/filename
        require(p.is_file() and not p.is_symlink() and p.stat().st_mode & 0o077==0 and p.stat().st_size==report[skey],'Private staged archive differs')
        with p.open('rb') as stream:
            require(hashlib.file_digest(stream,'sha256').hexdigest()==report[hkey],'Staged archive digest differs')
            verify_stream(stream,report[ikey])
    def write(name,data):
        fd=os.open(target/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
    write('accepted-evidence-SHA256SUMS',manifest_bytes)
    write('NOTICE.txt',b'INTERNAL STAGING ONLY. No distribution or release authorization. Paired license inventory and legal review remain required.\\n')
    # Publish the admission receipt last. Failed or interrupted staging cannot
    # be accepted by stage_delivery_candidate without this exact receipt.
    write('runtime-package-rehearsal.json',report_bytes)
    fd=os.open(target,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    return {'classification':'SCOPED_PRIVATE_ARCHIVE_HANDOFF_COMPLETED_NOT_RELEASE','app_image_id':report['image_id'],'model_image_id':report['model_image_id'],'archive_bytes_verified':'PASS','local_staging':'PASS','encrypted_retention':'NOT_RUN','permanent_retention':'NOT_ESTABLISHED','release_authorized':False}

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='complete':
        result=complete(sys.argv[2],sys.argv[3])
    elif len(sys.argv)==6:
        result=copy_archive(sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),sys.argv[5])
    else:raise SystemExit('Expected archive handoff or complete command')
    print(json.dumps(result,sort_keys=True))
