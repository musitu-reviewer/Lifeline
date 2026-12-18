"""Two-runner encrypted synthetic native database transfer.

Run only in the exact GitHub matrix recovery workflow. No production data,
credentials, plaintext SQL dumps or private recipient keys are uploaded.
"""
import argparse,base64,hashlib,json,os,re,secrets,socket,subprocess,tempfile,time,urllib.parse,urllib.request
from pathlib import Path
from cross_runner_crypto import generate_recipient,seal,unseal,canonical,MAX_PAYLOAD
from github_qualification_context import native_runtime, EXACT_RECOVERY_WORKFLOW, validate_exact_recovery
from cross_runner_site_files import snapshot,prepare as prepare_files,restore as restore_files,manifest_sha

DB="lifeline_cross_restore"
SITE="lifeline-v4.test"
FIXTURE_KEYS={"lifeline_synthetic_demo","lifeline_accounting_fixture","lifeline_bank_fixture"}
WORKFLOW="Hospitality V4 separate runner synthetic recovery"
def require(v,m):
    if not v:raise ValueError(m)
def sha(v):return hashlib.sha256(v).hexdigest()
def identity():
    return {"repository":os.environ["GITHUB_REPOSITORY"],"commit":os.environ["GITHUB_SHA"],"run":os.environ["GITHUB_RUN_ID"],"attempt":os.environ["GITHUB_RUN_ATTEMPT"]}
def runner():
    name=os.environ.get("RUNNER_NAME","")
    require(bool(name),"Hosted runner identity unavailable")
    return sha((name+"\0"+socket.gethostname()).encode())
def admitted(role):
    require(os.environ.get("LIFELINE_RECOVERY_ROLE")==role and role in ("source","recipient"),"Exact synthetic recovery matrix role required")
    if os.environ.get("GITHUB_WORKFLOW")==EXACT_RECOVERY_WORKFLOW:
        require(validate_exact_recovery(os.environ)==role and native_runtime(os.environ)=="/work/bench","Exact retained pair fixture required")
    else:
        require(os.environ.get("GITHUB_WORKFLOW")==WORKFLOW and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and native_runtime(os.environ)=="/home/frappe/frappe-bench","Publisher fixture only")
    return Path(os.environ["GITHUB_WORKSPACE"]).resolve()
def keyfile():
    p=Path(os.environ["RUNNER_TEMP"]).resolve()
    require(p.is_dir(),"Runner private temp unavailable")
    i=identity()
    return p/("lifeline-cross-recovery-"+i["run"]+"-"+i["attempt"])/"recipient.key"
def read_json(p,limit=1024*1024):
    require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=limit,"Invalid private or public JSON file")
    return json.loads(p.read_bytes())
def write_exclusive(p,data,owner=None):
    with p.open("xb") as f:
        os.fchmod(f.fileno(),0o600)
        if owner is not None:os.fchown(f.fileno(),owner.st_uid,owner.st_gid)
        f.write(data);f.flush();os.fsync(f.fileno())
def public_record(root):
    p=root/"recipient-public/recipient.json"
    data=read_json(p)
    require(set(data)=={"classification","context","public_key","recipient_runner"} and data["classification"]=="SYNTHETIC_RECIPIENT_PUBLIC_KEY","Unexpected public record")
    ctx=data["context"]
    require(isinstance(ctx,dict) and set(ctx)==set(identity())|{"recipient_nonce"} and all(ctx[k]==v for k,v in identity().items()),"Public key run identity mismatch")
    require(re.fullmatch(r"[0-9a-f]{32}",ctx["recipient_nonce"]) and re.fullmatch(r"[0-9a-f]{64}",data["public_key"]) and re.fullmatch(r"[0-9a-f]{64}",data["recipient_runner"]),"Invalid public key metadata")
    return data
def prepare_recipient():
    root=admitted("recipient");private=keyfile()
    private.parent.mkdir(mode=0o700)
    private_key,public=generate_recipient()
    write_exclusive(private,private_key)
    p=root/"recipient-public";p.mkdir(mode=0o700)
    record={"classification":"SYNTHETIC_RECIPIENT_PUBLIC_KEY","context":{**identity(),"recipient_nonce":secrets.token_hex(16)},"public_key":public.hex(),"recipient_runner":runner()}
    write_exclusive(p/"recipient.json",canonical(record))
    print("Recipient public key created; private key remains on recipient runner")
def poll(kind):
    role="source" if kind=="public" else "recipient"
    admitted(role)
    i=identity()
    artifact=("cross-recovery-recipient-public-" if kind=="public" else "cross-recovery-encrypted-")+i["run"]+"-"+i["attempt"]
    token=os.environ.get("GH_TOKEN","")
    require(bool(token),"Read-only artifact metadata access required")
    url="https://api.github.com/repos/musitu-reviewer/Lifeline/actions/runs/"+i["run"]+"/artifacts?"+urllib.parse.urlencode({"name":artifact,"per_page":10})
    deadline=time.monotonic()+1200
    while time.monotonic()<deadline:
        req=urllib.request.Request(url,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","User-Agent":"LIFELINE-recovery-ci","X-GitHub-Api-Version":"2022-11-28"})
        with urllib.request.urlopen(req,timeout=30) as response:
            require(urllib.parse.urlsplit(response.geturl()).hostname=="api.github.com","Unexpected artifact metadata origin")
            raw=response.read(1024*1024+1)
        require(len(raw)<=1024*1024,"Artifact metadata too large")
        rows=json.loads(raw).get("artifacts",[])
        hits=[a for a in rows if a.get("name")==artifact and a.get("expired") is False]
        if hits:
            require(len(hits)==1 and hits[0].get("workflow_run",{}).get("id")==int(i["run"]) and re.fullmatch(r"sha256:[0-9a-f]{64}",hits[0].get("digest","")),"Artifact identity not established")
            print("Counterpart artifact finalized:",artifact)
            return
        time.sleep(5)
    raise ValueError("Counterpart artifact did not become available within bounded wait")
def run(args,input=None):
    p=subprocess.run(args,input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
    require(p.returncode==0,"Isolated native database command failed")
    return p.stdout
def fixture(a,role):
    root=admitted(role)
    require(os.getuid()==0,"Disposable database provisioning identity required")
    w=a.work.resolve()
    require(w.parent==Path("/tmp") and w.name.startswith("lifeline-native.") and w.is_dir(),"Exact disposable work directory required")
    cfgpath=a.config.resolve()
    require(cfgpath==Path(native_runtime(os.environ))/"sites"/SITE/"site_config.json" and not a.config.is_symlink(),"Exact synthetic site config required")
    cfg=read_json(cfgpath)
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_name")==DB and cfg.get("db_user",DB)==DB and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Exact disposable local database required")
    require(cfg.get("lifeline_accounting_fixture",{}).get("company")=="LIFELINE SYNTHETIC","Synthetic company required")
    state=a.state.resolve()
    require(state==w/"durable/durability-state.json" and state.parent.is_dir() and not a.state.is_symlink(),"Exact private state file required")
    return root,w,cfgpath,cfg,state
def export(a):
    root,w,cfgpath,cfg,state=fixture(a,"source")
    public=public_record(root)
    require(public["recipient_runner"]!=runner(),"Distinct runner execution required")
    oracle=read_json(state)
    require(oracle.get("room")=="TEST-01" and oracle.get("counts",{}).get("Payment Entry")==1 and oracle.get("counts",{}).get("Sales Invoice")==1,"Unexpected source financial oracle")
    s=w/"db/mysql.sock";require(s.is_socket(),"Source database socket absent")
    sql=run(["mariadb-dump","--no-defaults","--socket="+str(s),"-u","root","--single-transaction","--quick","--routines","--events","--triggers","--databases",DB])
    require(0<len(sql)<=MAX_PAYLOAD*3//4-1024*1024,"Unexpected logical backup size")
    attachments=snapshot(cfgpath.parent)
    require(any(row["path"].startswith("public/files/") for row in attachments) and any(row["path"].startswith("private/files/") for row in attachments),"Both synthetic attachment types required")
    payload={"db_name":DB,"source_runner":runner(),"recipient_runner":public["recipient_runner"],"fixture_config":{k:cfg[k] for k in FIXTURE_KEYS},"state":oracle,"sql_b64":base64.b64encode(sql).decode("ascii"),"site_files":attachments}
    header,cipher=seal(bytes.fromhex(public["public_key"]),public["context"],canonical(payload))
    dest=root/"encrypted-transfer";dest.mkdir(mode=0o700)
    write_exclusive(dest/"archive.bin",cipher)
    report={"classification":"SYNTHETIC_ENCRYPTED_CROSS_RUNNER_TRANSFER","header":header,"ciphertext_sha256":sha(cipher),"ciphertext_bytes":len(cipher),"source_runner":runner(),"recipient_runner":public["recipient_runner"],"private_key_uploaded":False,"plaintext_sql_uploaded":False,"plaintext_attachments_uploaded":False,"site_file_count":len(attachments),"site_file_manifest_sha256":manifest_sha(attachments),"release_authorized":False}
    write_exclusive(dest/"envelope.json",canonical(report))
    print(json.dumps({k:v for k,v in report.items() if k!="header"}))
def restore(a):
    root,w,cfgpath,cfg,state=fixture(a,"recipient")
    public=public_record(root);require(public["recipient_runner"]==runner(),"Wrong recipient runner")
    private=keyfile();require(private.is_file() and not private.is_symlink() and private.stat().st_size==32 and private.stat().st_mode&0o077==0,"Private recipient key unavailable")
    src=root/"encrypted-transfer";manifest=read_json(src/"envelope.json")
    require(manifest.get("classification")=="SYNTHETIC_ENCRYPTED_CROSS_RUNNER_TRANSFER" and manifest.get("release_authorized") is False and manifest.get("private_key_uploaded") is False and manifest.get("plaintext_sql_uploaded") is False and manifest.get("plaintext_attachments_uploaded") is False,"Unexpected source evidence")
    archive=src/"archive.bin"
    require(archive.is_file() and not archive.is_symlink() and 16<archive.stat().st_size<=MAX_PAYLOAD+16 and archive.stat().st_size==manifest["ciphertext_bytes"],"Invalid ciphertext file")
    ciphertext=archive.read_bytes();require(sha(ciphertext)==manifest["ciphertext_sha256"],"Ciphertext hash mismatch")
    # Authentication and context verification precede any destination mutation.
    payload=json.loads(unseal(private.read_bytes(),public["context"],manifest["header"],ciphertext))
    require(set(payload)=={"db_name","source_runner","recipient_runner","fixture_config","state","sql_b64","site_files"} and payload["db_name"]==DB and payload["recipient_runner"]==runner() and re.fullmatch(r"[0-9a-f]{64}",payload["source_runner"]) and payload["source_runner"]!=runner() and payload["source_runner"]==manifest.get("source_runner") and payload["recipient_runner"]==manifest.get("recipient_runner"),"Invalid cross-runner payload identity")
    fixture_cfg=payload["fixture_config"]
    require(set(fixture_cfg)==FIXTURE_KEYS and type(fixture_cfg["lifeline_synthetic_demo"]) is int and fixture_cfg["lifeline_synthetic_demo"]==1 and fixture_cfg["lifeline_accounting_fixture"]["company"]=="LIFELINE SYNTHETIC","Invalid authenticated fixture config")
    sql=base64.b64decode(payload["sql_b64"],validate=True)
    require(0<len(sql)<=MAX_PAYLOAD*3//4,"Invalid authenticated SQL size")
    attachments=payload["site_files"]
    require(manifest_sha(attachments)==manifest["site_file_manifest_sha256"] and len(attachments)==manifest["site_file_count"],"Authenticated attachment manifest mismatch")
    prepare_files(cfgpath.parent,attachments)
    s=w/"restored-db/mysql.sock"
    require(s.is_socket() and not (w/"db/mysql.sock").exists(),"Fresh restoration database required")
    db=["mariadb","--no-defaults","--socket="+str(s),"-u","root","--batch","--skip-column-names"]
    query=("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='"+DB+"';").encode()
    require(run(db,query).strip()==b"0","Destination schema is not empty")
    run(db,sql);require(run(db,query).strip()==b"1","Restored schema absent")
    password=cfg["db_password"]
    require(isinstance(password,str) and 8<=len(password)<=256 and all(32<=ord(c)<127 for c in password),"Invalid local synthetic credential")
    quoted=password.replace("'","''")
    run(db,("SET SESSION sql_mode='NO_BACKSLASH_ESCAPES'; CREATE USER '"+DB+"'@'127.0.0.1' IDENTIFIED BY '"+quoted+"'; GRANT ALL PRIVILEGES ON `"+DB+"`.* TO '"+DB+"'@'127.0.0.1';").encode())
    cfg.update(fixture_cfg)
    st=cfgpath.stat()
    with tempfile.NamedTemporaryFile(mode="wb",dir=cfgpath.parent,delete=False) as f:
        new=Path(f.name)
        try:
            os.fchmod(f.fileno(),0o600);os.fchown(f.fileno(),st.st_uid,st.st_gid)
            f.write(canonical(cfg));f.flush();os.fsync(f.fileno())
            os.replace(new,cfgpath)
        finally:
            new.unlink(missing_ok=True)
    restore_files(cfgpath.parent,attachments)
    write_exclusive(state,canonical(payload["state"]),state.parent.stat())
    print(json.dumps({"classification":"SYNTHETIC_CROSS_RUNNER_RESTORED_DATABASE","ciphertext_sha256":sha(ciphertext),"distinct_runner_fingerprints":True,"source_runner":payload["source_runner"],"recipient_runner":payload["recipient_runner"],"fresh_schema":True,"recipient_private_key_transferred":False,"site_file_count":len(attachments),"site_file_manifest_sha256":manifest_sha(attachments),"attachment_bytes":"PASS","physical_separate_host":"NOT_ESTABLISHED","release_authorized":False}))
def cleanup():
    admitted("recipient")
    p=keyfile();p.unlink(missing_ok=True)
    if p.parent.exists():p.parent.rmdir()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("prepare-recipient","wait-public","wait-encrypted","export","restore","cleanup"))
    p.add_argument("--work",type=Path);p.add_argument("--config",type=Path);p.add_argument("--state",type=Path)
    a=p.parse_args();os.umask(0o077)
    if a.phase=="prepare-recipient":prepare_recipient()
    elif a.phase=="wait-public":poll("public")
    elif a.phase=="wait-encrypted":poll("encrypted")
    elif a.phase=="cleanup":cleanup()
    else:
        require(all(x is not None for x in (a.work,a.config,a.state)),"Exact fixture paths required")
        (export if a.phase=="export" else restore)(a)
if __name__=="__main__":main()
