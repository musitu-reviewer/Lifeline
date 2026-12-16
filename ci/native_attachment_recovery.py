"""Authenticated attachment recovery for the exact disposable combined fixture."""
import argparse,hashlib,json,os,pathlib,stat
from cross_runner_site_files import ROOTS,snapshot,restore,manifest_sha,validated
AAD=b"LIFELINE synthetic attachment snapshot v1"
MAX_ARCHIVE=24*1024*1024
def require(ok,msg):
    if not ok:raise ValueError(msg)
def seal(rows,key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    validated(rows)
    require(all(any(r["path"].startswith(rel+"/") for r in rows) for rel in ROOTS),"Both attachment classes required")
    raw=json.dumps(rows,sort_keys=True,separators=(",",":")).encode()
    require(len(raw)<MAX_ARCHIVE-28,"Attachment archive limit")
    nonce=os.urandom(12)
    return nonce+AESGCM(key).encrypt(nonce,raw,AAD)
def open_archive(cipher,key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    require(28<len(cipher)<=MAX_ARCHIVE and len(key)==32,"Invalid archive")
    rows=json.loads(AESGCM(key).decrypt(cipher[:12],cipher[12:],AAD))
    validated(rows)
    return rows
def restore_preserving_source(site,preserved,rows):
    site=pathlib.Path(site);preserved=pathlib.Path(preserved)
    validated(rows)
    require(snapshot(site)==rows,"Source attachment snapshot changed")
    require(preserved.parent==site and not preserved.exists() and not preserved.is_symlink(),"Invalid preservation location")
    preserved.mkdir(mode=0o700)
    # Move only the bounded fixture attachment directories on the same
    # filesystem. No source bytes are deleted, including on failure.
    for rel in ROOTS:
        src=site/rel;dest=preserved/rel;st=src.stat()
        dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        src.rename(dest)
        src.mkdir(mode=stat.S_IMODE(st.st_mode))
        if os.getuid()==0:os.chown(src,st.st_uid,st.st_gid)
        os.chmod(src,stat.S_IMODE(st.st_mode))
    require(not snapshot(site),"Destination not empty")
    require(snapshot(preserved)==rows,"Original attachment preservation failed")
    restore(site,rows)
    require(snapshot(site)==snapshot(preserved)==rows,"Exact restored bytes mismatch")
    return rows
def main():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    from github_qualification_context import native_runtime
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("backup","restore"));p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--config",type=pathlib.Path,required=True);a=p.parse_args()
    require(native_runtime(os.environ)=="/work/bench" and os.getuid()==0 and os.environ.get("LIFELINE_QUALIFICATION_MODE","financial")=="financial","Exact combined synthetic fixture required")
    os.umask(0o077)
    w=a.work.resolve();site=pathlib.Path("/work/bench/sites/lifeline-v4.test")
    require(w.parent==pathlib.Path("/tmp") and w.name.startswith("lifeline-native.") and w.is_dir(),"Invalid fixture root")
    require(a.config.resolve()==site/"site_config.json" and not a.config.is_symlink(),"Invalid site config")
    cfg=json.loads(a.config.read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306 and cfg.get("lifeline_accounting_fixture",{}).get("company")=="LIFELINE SYNTHETIC","Synthetic fixture required")
    private=w/"attachment-recovery-private";archive=private/"attachments.aesgcm";keyfile=private/"key"
    if a.phase=="backup":
        require((w/"db/mysql.sock").is_socket(),"Original database not running")
        private.mkdir(mode=0o700)
        rows=snapshot(site);key=AESGCM.generate_key(bit_length=256);cipher=seal(rows,key)
        for path,data in ((archive,cipher),(keyfile,key)):
            with path.open("xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        require(open_archive(cipher,key)==rows,"Attachment backup round trip")
        bad=cipher[:-1]+bytes([cipher[-1]^1])
        try:open_archive(bad,key)
        except InvalidTag:pass
        else:raise ValueError("Tampered attachment archive accepted")
        result={"classification":"SYNTHETIC_EXACT_IMAGE_ATTACHMENT_BACKUP","tamper_rejected":True,"key_published":False,"archive_published":False}
    else:
        require((w/"restored-db/mysql.sock").is_socket() and not (w/"db/mysql.sock").exists(),"Fresh restored database required")
        require(all(p.is_file() and not p.is_symlink() and p.stat().st_mode&0o077==0 for p in (archive,keyfile)),"Private archive material invalid")
        cipher=archive.read_bytes();key=keyfile.read_bytes()
        rows=open_archive(cipher,key)
        restore_preserving_source(site,site/".lifeline-qualification-preserved",rows)
        result={"classification":"SYNTHETIC_EXACT_IMAGE_ATTACHMENT_RESTORE","fresh_destination":True,"source_preserved":True,"attachment_bytes":"PASS","physical_host":"NOT_RUN"}
        archive.unlink();keyfile.unlink();private.rmdir()
    result.update(ciphertext_sha256=hashlib.sha256(cipher).hexdigest(),site_file_count=len(rows),site_file_manifest_sha256=manifest_sha(rows),release_authorized=False)
    print(json.dumps(result))
if __name__=="__main__":main()
