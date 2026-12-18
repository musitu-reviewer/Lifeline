"""Offline metadata validation only. Never provisions or admits a production site.

No passwords, keys, customer records, database access or network requests.
Configuration claims must later be reconciled against actual authorized masters,
custody and acceptance evidence. Do not treat this digest as an approval.
"""
import hashlib,json,pathlib,re,sys

def require(ok,msg):
    if not ok:raise ValueError(msg)
def exact(obj,fields):
    require(isinstance(obj,dict) and set(obj)==set(fields.split()),"Unexpected or missing configuration fields")
def match(v,pattern):
    return isinstance(v,str) and re.fullmatch(pattern,v) is not None
def named(v):
    return isinstance(v,str) and 1<=len(v)<=160 and v==v.strip() and all(32<=ord(c)<127 for c in v) and not re.search(r"\b(?:synthetic|fixture|placeholder|tbd|todo|changeme)\b",v,re.I)
def identifier(v):
    return named(v) and match(v,r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
def identity(v):
    return named(v) and match(v,r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}") and not v.lower().endswith((".test",".invalid",".localhost"))

def validate(cfg):
    exact(cfg,"schema_version property_id site runtime finance access custody deployment approval_references")
    require(type(cfg["schema_version"]) is int and cfg["schema_version"]==1 and identifier(cfg["property_id"]),"Unsupported property configuration")
    site=cfg["site"]
    require(match(site,r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+") and len(site)<=253 and not site.endswith((".test",".invalid",".localhost")),"Non-fixture DNS site required")
    r=cfg["runtime"];exact(r,"source_commit app_image_id model_image_id")
    require(match(r["source_commit"],r"[0-9a-f]{64}") and all(match(r[k],r"sha256:[0-9a-f]{64}") for k in ("app_image_id","model_image_id")) and r["app_image_id"]!=r["model_image_id"],"Exact distinct runtime identities required")
    f=cfg["finance"];exact(f,"company currency database_timezone business_timezone item price_list income_account receivable_account cash_account bank_account cost_center cash_mode bank_mode tax_review_reference fiscal_review_reference")
    require(f["currency"]=="USD" and f["database_timezone"]=="UTC" and f["business_timezone"]=="Africa/Harare","Only current scoped currency and time contract supported")
    require(all(named(v) for v in f.values()),"Unresolved finance mapping")
    require(len({f[k].casefold() for k in ("income_account","receivable_account","cash_account","bank_account")})==4 and f["cash_mode"].casefold()!=f["bank_mode"].casefold(),"Distinct finance accounts and tender modes required")
    require(all(identifier(f[k]) for k in ("tax_review_reference","fiscal_review_reference")),"Explicit tax and fiscal review references required")
    a=cfg["access"];exact(a,"reception_roles manager_roles administrator_identity reception_identity manager_identity")
    require(a["reception_roles"]==["Lifeline Reception"] and a["manager_roles"]==["Lifeline Manager"],"Exact least-privilege role declarations required")
    users=[a[k] for k in ("administrator_identity","reception_identity","manager_identity")]
    require(all(identity(u) for u in users) and len({u.casefold() for u in users})==3,"Distinct named operator identities required")
    c=cfg["custody"];exact(c,"database_credential_ref site_encryption_ref backup_key_ref recovery_credential_ref primary_custodian recovery_custodian rpo_minutes rto_minutes")
    refs=[c[k] for k in ("database_credential_ref","site_encryption_ref","backup_key_ref","recovery_credential_ref")]
    require(all(match(v,r"custody:[A-Za-z0-9][A-Za-z0-9._-]{0,100}") for v in refs) and len(set(refs))==4,"Separate non-secret custody references required")
    require(all(identifier(c[k]) for k in ("primary_custodian","recovery_custodian")) and c["primary_custodian"].casefold()!=c["recovery_custodian"].casefold(),"Distinct custodian references required")
    require(all(type(c[k]) is int and 1<=c[k]<=10080 for k in ("rpo_minutes","rto_minutes")),"Explicit bounded recovery targets required")
    d=cfg["deployment"];exact(d,"database_host tls_required persistent_database persistent_site_files offline_model external_tools_enabled provider_payments_enabled")
    require(d["database_host"]=="127.0.0.1" and all(d[k] is True for k in ("tls_required","persistent_database","persistent_site_files","offline_model")) and all(d[k] is False for k in ("external_tools_enabled","provider_payments_enabled")),"Restricted deployment plan required")
    p=cfg["approval_references"];exact(p,"property_owner financial_mapping privacy production_path")
    require(all(identifier(v) for v in p.values()) and len(set(p.values()))==4,"Explicit distinct approval references required")
    digest=hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"classification":"SCOPED_PRODUCTION_CONFIGURATION_SHAPE_NOT_ADMISSION","configuration_sha256":digest,"configuration_shape":"PASS_SCOPED","source_commit":r["source_commit"],"app_image_id":r["app_image_id"],"model_image_id":r["model_image_id"],"native_master_readback":"NOT_RUN","operator_identity_verification":"NOT_RUN","custody_verification":"NOT_RUN","approval_reference_verification":"NOT_RUN","production_application_path":"NOT_QUALIFIED","production_admission":False,"release_authorized":False}

def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,"Duplicate configuration field")
        result[k]=v
    return result
if __name__=="__main__":
    try:
        require(len(sys.argv)==2,"Expected private configuration metadata file")
        p=pathlib.Path(sys.argv[1])
        require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=65536,"Invalid bounded configuration input")
        print(json.dumps(validate(json.loads(p.read_bytes(),object_pairs_hook=unique)),sort_keys=True))
    except (ValueError,TypeError,KeyError,OSError):
        raise SystemExit("Production configuration preflight refused; inspect private metadata locally")
