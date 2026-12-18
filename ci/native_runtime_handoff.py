"""Authenticated state transfer between disposable full-runtime containers.

Only synthetic state, with a separately mounted local ephemeral key. No
customer data, production database, external transport or artifact upload.
"""
import argparse,base64,hashlib,json,os,pathlib,re,stat,tempfile
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from cross_runner_site_files import snapshot,validated,prepare,restore,manifest_sha,ROOTS
from native_backup_restore import command

DB="lifeline_full_transition"
FIXTURE={"lifeline_synthetic_demo","lifeline_accounting_fixture","lifeline_bank_fixture"}
LIMIT=96*1024*1024
SQL_LIMIT=48*1024*1024
SCENARIOS={"success","failed-post-migration","interrupted-post-migration"}
def require(ok,msg):
    if not ok:raise ValueError(msg)
def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(value):return hashlib.sha256(value).hexdigest()
def aad(ctx):
    require(isinstance(ctx,dict) and set(ctx)=={"repository","run","attempt","scenario","prior","target"},"Invalid transition context")
    require(ctx["repository"]=="musitu-reviewer/Lifeline" and ctx["scenario"] in SCENARIOS and all(isinstance(ctx[k],str) and re.fullmatch(r"[1-9][0-9]*",ctx[k]) for k in ("run","attempt")),"Unexpected transition context")
    require(all(isinstance(ctx[k],str) and re.fullmatch(r"sha256:[0-9a-f]{64}",ctx[k]) for k in ("prior","target")) and ctx["prior"]!=ctx["target"],"Distinct exact runtime revisions required")
    return b"LIFELINE full runtime synthetic state v1\0"+canonical(ctx)
def validate(payload):
    require(isinstance(payload,dict) and set(payload)=={"db_name","sql_b64","fixture_config","state","site_files"} and payload["db_name"]==DB,"Unexpected database handoff identity")
    config=payload["fixture_config"]
    require(isinstance(config,dict) and set(config) in (FIXTURE,FIXTURE|{"encryption_key"}),"Unexpected fixture config")
    require(type(config.get("lifeline_synthetic_demo")) is int and config["lifeline_synthetic_demo"]==1 and isinstance(config["lifeline_accounting_fixture"],dict) and config["lifeline_accounting_fixture"].get("company")=="LIFELINE SYNTHETIC" and isinstance(config["lifeline_bank_fixture"],dict),"Synthetic company required")
    if "encryption_key" in config:
        require(isinstance(config["encryption_key"],str) and 1<=len(config["encryption_key"])<=256,"Invalid synthetic encryption key")
    state=payload["state"]
    require(isinstance(state,dict) and state.get("room")=="TEST-01" and isinstance(state.get("counts"),dict) and isinstance(state.get("ledger"),dict) and set(state["ledger"])=={"invoice","payment"},"Native payment oracle required")
    require(all(type(state["counts"].get(n)) is int and state["counts"][n]==1 for n in ("Payment Entry","Sales Invoice","Lifeline Receipt Intent")),"Native transaction counts differ")
    rows=payload["site_files"];validated(rows)
    require(all(any(r["path"].startswith(rel+"/") for r in rows) for rel in ROOTS),"Both synthetic attachment classes required")
    raw=payload["sql_b64"]
    require(isinstance(raw,str) and 0<len(raw)<=4*((SQL_LIMIT+2)//3),"SQL backup exceeds bound")
    sql=base64.b64decode(raw,validate=True)
    require(0<len(sql)<=SQL_LIMIT,"Invalid SQL backup")
    return sql
def seal(key,ctx,payload):
    require(type(key) is bytes and len(key)==32,"Invalid handoff key")
    validate(payload);raw=canonical(payload)
    require(0<len(raw)<=LIMIT-28,"Synthetic state exceeds archive bound")
    nonce=os.urandom(12)
    return nonce+AESGCM(key).encrypt(nonce,raw,aad(ctx))
def unseal(key,ctx,data):
    require(type(key) is bytes and len(key)==32 and type(data) is bytes and 28<len(data)<=LIMIT,"Invalid encrypted state")
    try:raw=AESGCM(key).decrypt(data[:12],data[12:],aad(ctx))
    except InvalidTag:raise ValueError("Synthetic handoff authentication failed") from None
    payload=json.loads(raw);validate(payload)
    return payload
def private_root(p):
    p=pathlib.Path(p)
    require(p.is_dir() and not p.is_symlink() and p.resolve()==p and stat.S_IMODE(p.stat().st_mode)==0o700,"Private mount required")
    return p
def private_read(p,limit):
    require(p.is_file() and not p.is_symlink() and p.stat().st_nlink==1 and stat.S_IMODE(p.stat().st_mode)==0o600 and 0<p.stat().st_size<=limit,"Private file identity or size differs")
    return p.read_bytes()
def exclusive(p,data):
    with p.open("xb") as f:
        os.fchmod(f.fileno(),0o600);f.write(data);f.flush();os.fsync(f.fileno())
def read_json(p,limit=1024*1024):
    require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=limit,"Invalid synthetic fixture JSON")
    return json.loads(p.read_bytes())
def fixture(a):
    from github_qualification_context import native_runtime
    mode=os.environ.get("LIFELINE_QUALIFICATION_MODE")
    require(mode in ("full-transition-prior","full-transition-target","full-transition-rollback") and os.getuid()==0 and native_runtime(os.environ)=="/work/bench","Exact combined synthetic transition required")
    require(mode==("full-transition-prior" if a.phase=="export" else "full-transition-"+os.environ.get("LIFELINE_TRANSITION_ROLE","")),"Transition role differs")
    ctx={"repository":os.environ["GITHUB_REPOSITORY"],"run":os.environ["GITHUB_RUN_ID"],"attempt":os.environ["GITHUB_RUN_ATTEMPT"],"scenario":os.environ["LIFELINE_UPGRADE_SCENARIO"],"prior":os.environ["LIFELINE_PRIOR_IMAGE"],"target":os.environ["LIFELINE_TARGET_IMAGE"]}
    aad(ctx)
    w=a.work.resolve();cfgpath=a.config.resolve();state=a.state.resolve()
    require(w.parent==pathlib.Path("/tmp") and w.name.startswith("lifeline-native.") and w.is_dir(),"Exact disposable fixture directory required")
    require(cfgpath==pathlib.Path("/work/bench/sites/lifeline-v4.test/site_config.json") and not a.config.is_symlink() and state==w/"durable/durability-state.json" and state.parent.is_dir() and not a.state.is_symlink(),"Exact synthetic site/state required")
    cfg=read_json(cfgpath)
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_name")==DB and cfg.get("db_user",DB)==DB and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306 and cfg.get("lifeline_accounting_fixture",{}).get("company")=="LIFELINE SYNTHETIC","Synthetic database only")
    data=private_root("/transition-state");keys=private_root("/transition-key")
    return ctx,w,cfgpath,cfg,state,data,keys
def export(a):
    ctx,w,cfgpath,cfg,state,data,keys=fixture(a)
    require(not any(data.iterdir()) and not any(keys.iterdir()),"Prior state already exists")
    socket=w/"db/mysql.sock";require(socket.is_socket(),"Source database absent")
    sql=command(["mariadb-dump","--no-defaults","--socket="+str(socket),"-u","root","--single-transaction","--quick","--routines","--events","--triggers","--databases",DB])
    require(0<len(sql)<=SQL_LIMIT,"Synthetic SQL exceeds bound")
    rows=snapshot(cfgpath.parent)
    payload={"db_name":DB,"fixture_config":{k:cfg[k] for k in FIXTURE|{"encryption_key"} if k in cfg},"state":read_json(state),"sql_b64":base64.b64encode(sql).decode(),"site_files":rows}
    key=AESGCM.generate_key(bit_length=256);cipher=seal(key,ctx,payload)
    require(unseal(key,ctx,cipher)==payload,"Encrypted source readback differs")
    exclusive(keys/"key",key);exclusive(data/"state.aesgcm",cipher)
    print(json.dumps({"classification":"SCOPED_NATIVE_TRANSITION_ENCRYPTED_SOURCE","ciphertext_sha256":digest(cipher),"ciphertext_bytes":len(cipher),"native_ledger_sha256":digest(canonical(payload["state"]["ledger"])),"attachment_manifest_sha256":manifest_sha(rows),"key_published":False,"release_authorized":False}))
def import_state(a):
    ctx,w,cfgpath,cfg,state,data,keys=fixture(a)
    cipher=private_read(data/"state.aesgcm",LIMIT);key=private_read(keys/"key",32)
    payload=unseal(key,ctx,cipher);sql=validate(payload)
    rows=payload["site_files"];prepare(cfgpath.parent,rows)
    socket=w/"restored-db/mysql.sock"
    require(socket.is_socket() and not (w/"db/mysql.sock").exists() and not state.exists(),"Fresh synthetic restore destination required")
    db=["mariadb","--no-defaults","--socket="+str(socket),"-u","root","--batch","--skip-column-names"]
    query=("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='"+DB+"';").encode()
    require(command(db,query).strip()==b"0","Restore destination schema exists")
    command(db,sql)
    require(command(db,query).strip()==b"1","Restored schema absent")
    password=cfg["db_password"]
    require(isinstance(password,str) and 8<=len(password)<=256 and all(32<=ord(c)<127 for c in password),"Unexpected synthetic database credential")
    quoted=password.replace("'","''")
    command(db,("SET SESSION sql_mode='NO_BACKSLASH_ESCAPES'; CREATE USER '"+DB+"'@'127.0.0.1' IDENTIFIED BY '"+quoted+"'; GRANT ALL PRIVILEGES ON `"+DB+"`.* TO '"+DB+"'@'127.0.0.1';").encode())
    cfg.update(payload["fixture_config"])
    owner=cfgpath.stat()
    with tempfile.NamedTemporaryFile(dir=cfgpath.parent,delete=False) as f:
        new=pathlib.Path(f.name)
        try:
            os.fchmod(f.fileno(),0o600);os.fchown(f.fileno(),owner.st_uid,owner.st_gid)
            f.write(canonical(cfg));f.flush();os.fsync(f.fileno());os.replace(new,cfgpath)
        finally:new.unlink(missing_ok=True)
    restore(cfgpath.parent,rows)
    exclusive(state,canonical(payload["state"]));os.chown(state,owner.st_uid,owner.st_gid)
    print(json.dumps({"classification":"SCOPED_NATIVE_TRANSITION_AUTHENTICATED_RESTORE","ciphertext_sha256":digest(cipher),"fresh_schema":True,"native_ledger_sha256":digest(canonical(payload["state"]["ledger"])),"attachment_manifest_sha256":manifest_sha(rows),"attachment_bytes":"PASS","release_authorized":False}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("export","restore"))
    for name in ("work","config","state"):p.add_argument("--"+name,type=pathlib.Path,required=True)
    args=p.parse_args();os.umask(0o077)
    (export if args.phase=="export" else import_state)(args)
