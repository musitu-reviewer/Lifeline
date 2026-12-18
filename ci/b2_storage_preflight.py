"""Read-only admission of the owner-selected private Lifeline B2 bucket."""
import json
import os
import re
import subprocess
import sys

BUCKET="musitu-lifeline-runtime-v4"
ENDPOINT=re.compile(r"(?:https://)?(s3\.([a-z]{2}-[a-z]+-[0-9]{3})\.backblazeb2\.com)/?")
def require(ok,message):
    if not ok: raise ValueError(message)

def endpoint_identity(value):
    match=ENDPOINT.fullmatch(value or "")
    require(match is not None,"Invalid B2 regional HTTPS endpoint")
    return "https://"+match[1],match[2]

def admission(endpoint,call):
    url,region=endpoint_identity(endpoint)
    acl=call(url,region,"get-bucket-acl")
    owner=acl.get("Owner",{}).get("ID")
    grants=acl.get("Grants")
    require(isinstance(owner,str) and bool(owner) and isinstance(grants,list)
            and len(grants)==1 and grants[0].get("Grantee",{}).get("Type")=="CanonicalUser"
            and grants[0]["Grantee"].get("ID")==owner and grants[0].get("Permission")=="FULL_CONTROL",
            "Bucket ACL is not exclusively owner-private")
    encryption=call(url,region,"get-bucket-encryption")
    rules=encryption.get("ServerSideEncryptionConfiguration",{}).get("Rules",[])
    require(len(rules)==1 and rules[0].get("ApplyServerSideEncryptionByDefault",{}).get("SSEAlgorithm")=="AES256",
            "B2 server-side encryption not enabled")
    versions=call(url,region,"list-object-versions")
    require(versions.get("IsTruncated") is False,"Bucket version inventory incomplete")
    sizes=[row.get("Size") for row in versions.get("Versions",[])]
    require(all(type(n) is int and n>=0 for n in sizes),"Invalid bucket version inventory")
    uploads=call(url,region,"list-multipart-uploads")
    require(uploads.get("IsTruncated") is False and not uploads.get("Uploads"),"Pending multipart uploads require reconciliation")
    return {"classification":"SCOPED_PRIVATE_B2_READ_ONLY_ADMISSION_NOT_RELEASE",
            "private_bucket":"PASS","server_side_encryption":"PASS","stored_version_bytes":sum(sizes),
            "object_versions":len(sizes),"account_capacity":"NOT_VERIFIED","archive_uploaded":False,
            "release_authorized":False}

def aws_call(url,region,operation):
    require(operation in {"get-bucket-acl","get-bucket-encryption","list-object-versions","list-multipart-uploads"},"Unexpected S3 operation")
    env={"PATH":os.environ["PATH"],"HOME":os.environ["HOME"],
         "AWS_ACCESS_KEY_ID":os.environ["B2_KEY_ID"],"AWS_SECRET_ACCESS_KEY":os.environ["B2_APPLICATION_KEY"],
         "AWS_EC2_METADATA_DISABLED":"true","AWS_CONFIG_FILE":"/dev/null","AWS_SHARED_CREDENTIALS_FILE":"/dev/null",
         "AWS_MAX_ATTEMPTS":"2","AWS_PAGER":"","AWS_CLI_AUTO_PROMPT":"off"}
    args=["aws","--endpoint-url",url,"--region",region,"--output","json","--no-cli-pager","--no-paginate","s3api",operation,"--bucket",BUCKET]
    try:
        r=subprocess.run(args,env=env,capture_output=True,timeout=60)
    except (OSError,subprocess.TimeoutExpired):
        raise ValueError("B2 read-only operation unavailable: "+operation) from None
    if r.returncode:
        raise ValueError("B2 read-only operation refused: "+operation)
    require(len(r.stdout)<=8*1024*1024,"B2 inventory response exceeds bound")
    return json.loads(r.stdout)

if __name__=="__main__":
    try:
        missing=[n for n in ("B2_KEY_ID","B2_APPLICATION_KEY","B2_S3_ENDPOINT","RESTIC_PASSWORD") if not os.environ.get(n)]
        require(not missing,"Required backup secret names unavailable to runner: "+", ".join(missing))
        result=admission(os.environ["B2_S3_ENDPOINT"],aws_call)
        print(json.dumps(result,sort_keys=True))
    except (ValueError,OSError,KeyError,TypeError):
        # Never emit endpoint values, credentials, response bodies or CLI stderr.
        exc=sys.exc_info()[1]
        if type(exc) is ValueError and not isinstance(exc,json.JSONDecodeError):
            print(str(exc),file=sys.stderr)
        else: print("B2 admission refused",file=sys.stderr)
        raise SystemExit(1)
