"""Encrypted logical backup of the exact disposable CI database only.
No live credentials, archive, encryption key or SQL data may be published.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

AAD=b"LIFELINE synthetic MariaDB logical backup v1"
LIMIT=256*1024*1024
def require(ok,msg):
    if not ok: raise ValueError(msg)

def exclusive(path,data):
    with path.open("xb") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())

def command(args, input=None):
    result=subprocess.run(args,input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
    require(result.returncode==0,"Disposable database command failed")
    return result.stdout

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("backup","restore"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--config",type=Path,required=True)
    a=p.parse_args()
    from github_qualification_context import validate
    validate(os.environ,"native_erpnext_baseline")
    require(os.getuid()==0,"Disposable provisioning identity required")
    os.umask(0o077)
    w=a.work.resolve()
    require(w.parent==Path("/tmp") and w.name.startswith("lifeline-native.") and w.is_dir(),"Exact disposable fixture required")
    config=a.config.resolve()
    require(config==Path("/home/frappe/frappe-bench/sites/lifeline-v4.test/site_config.json"),"Exact synthetic site required")
    cfg=json.loads(config.read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Local synthetic database only")
    name=cfg["db_name"]; user=cfg.get("db_user",name); password=cfg["db_password"]
    require(all(isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9_]{1,64}",v) for v in (name,user)),"Invalid synthetic database identity")
    require(isinstance(password,str) and 8<=len(password)<=256 and all(32<=ord(c)<127 for c in password),"Unexpected disposable database credential")
    recovery=w/"recovery-private"; keydir=w/"recovery-key-private"
    archive=recovery/"backup.aesgcm"; keyfile=keydir/"key"
    if a.phase=="backup":
        recovery.mkdir(mode=0o700); keydir.mkdir(mode=0o700)
        socket=w/"db/mysql.sock"
        require(socket.is_socket(),"Original database socket absent")
        dump=command(["mariadb-dump","--no-defaults","--socket="+str(socket),"-u","root","--single-transaction","--quick","--routines","--events","--triggers","--databases",name])
        require(0<len(dump)<=LIMIT,"Backup outside bounded fixture size")
        key=AESGCM.generate_key(bit_length=256); nonce=os.urandom(12)
        encrypted=nonce+AESGCM(key).encrypt(nonce,dump,AAD)
        exclusive(keyfile,key); exclusive(archive,encrypted)
        require(AESGCM(key).decrypt(encrypted[:12],encrypted[12:],AAD)==dump,"Authenticated backup round trip failed")
        tampered=bytearray(encrypted); tampered[-1]^=1
        try: AESGCM(key).decrypt(bytes(tampered[:12]),bytes(tampered[12:]),AAD)
        except InvalidTag: pass
        else: raise ValueError("Tampered ciphertext admitted")
        print(json.dumps({"classification":"SYNTHETIC_ENCRYPTED_DB_BACKUP","cipher":"AES-256-GCM","ciphertext_sha256":hashlib.sha256(encrypted).hexdigest(),"ciphertext_bytes":len(encrypted),"tamper_rejected":True,"key_published":False,"archive_published":False,"release_authorized":False}))
    else:
        socket=w/"restored-db/mysql.sock"
        require(socket.is_socket() and (w/"db").is_dir() and not (w/"db/mysql.sock").exists(),"Fresh restoration database required; source preserved offline")
        db=["mariadb","--no-defaults","--socket="+str(socket),"-u","root","--batch","--skip-column-names"]
        query=("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='"+name+"';").encode()
        require(command(db,query).strip()==b"0","Restore destination is not empty")
        require(archive.is_file() and not archive.is_symlink() and keyfile.is_file() and not keyfile.is_symlink(),"Private backup material missing")
        encrypted=archive.read_bytes(); key=keyfile.read_bytes()
        require(28<len(encrypted)<=LIMIT+28 and len(key)==32,"Invalid encrypted backup")
        dump=AESGCM(key).decrypt(encrypted[:12],encrypted[12:],AAD)
        command(db,dump)
        require(command(db,query).strip()==b"1","Restored schema missing")
        # Restore only the restricted disposable site login, never global grants.
        quoted=password.replace("'","''")
        sql=("SET SESSION sql_mode='NO_BACKSLASH_ESCAPES'; CREATE USER '"+user+"'@'127.0.0.1' IDENTIFIED BY '"+quoted+"'; GRANT ALL PRIVILEGES ON `"+name+"`.* TO '"+user+"'@'127.0.0.1';").encode()
        command(db,sql)
        print(json.dumps({"classification":"SYNTHETIC_ENCRYPTED_DB_RESTORE","ciphertext_sha256":hashlib.sha256(encrypted).hexdigest(),"fresh_schema":True,"source_preserved_offline":True,"separate_host":"NOT_RUN","release_authorized":False}))
if __name__=="__main__": main()
