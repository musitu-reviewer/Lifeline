"""Archive every retained artifact in the fixed public Lifeline repository.

Download only GitHub's own artifact endpoint, retain ZIPs opaque and verify
provider digests. Never execute/extract artifacts, copy secrets, or log URLs.
"""
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO="musitu-reviewer/Lifeline"
BASE="https://api.github.com/repos/"+REPO
ROOT=Path("recovery-vault")
RAW=ROOT/"artifact-bytes"
OUT=ROOT/"volumes"
LIMIT=400*1024*1024
CHUNK=5*1024*1024
TOKEN=os.environ["GH_TOKEN"]
assert os.environ["GITHUB_REPOSITORY"]==REPO
assert os.environ["GITHUB_REPOSITORY_ID"]=="1498891738"
assert os.environ["GITHUB_REF"]=="refs/heads/backup/full-recovery-20261216-04188233"
assert ROOT.is_dir() and not RAW.exists() and not OUT.exists()
RAW.mkdir();OUT.mkdir()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

opener=urllib.request.build_opener(NoRedirect)
def api(path):
    assert path.startswith("/") and not path.startswith("//")
    req=urllib.request.Request(BASE+path,headers={"Authorization":"Bearer "+TOKEN,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"Lifeline-recovery-backup"})
    return opener.open(req,timeout=90)

def listing(cutoff):
    items={}
    for page in range(1,51):
        with api(f"/actions/artifacts?per_page=100&page={page}") as res:
            rows=json.load(res)["artifacts"]
        if not rows:break
        for a in rows:
            if a["created_at"]<=cutoff:
                items[int(a["id"])]={
                    "id":int(a["id"]),"name":a["name"],"size":int(a["size_in_bytes"]),
                    "digest":a.get("digest"),"expired":bool(a["expired"]),
                    "created_at":a["created_at"],"expires_at":a["expires_at"],
                    "workflow_run":a.get("workflow_run")
                }
        if len(rows)<100:break
    else:raise RuntimeError("Artifact inventory exceeded bound")
    return items

cutoff=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
items=listing(cutoff);other=listing(cutoff)
assert items==other,"Artifact inventory changed during snapshot"
rows=sorted(items.values(),key=lambda x:x["id"])
assert rows and len(rows)<=5000 and sum(a["size"] for a in rows)<=LIMIT
(ROOT/"artifact-inventory.json").write_text(json.dumps({"classification":"RETAINED_REPOSITORY_ARTIFACT_INVENTORY","repository":REPO,"cutoff_utc":cutoff,"artifacts":rows},indent=2)+"\n")

def download(a):
    aid=a["id"]
    if a["expired"]:return {"id":aid,"status":"EXPIRED"}
    expected=a["digest"]
    if not isinstance(expected,str) or not re.fullmatch(r"sha256:[a-f0-9]{64}",expected):
        return {"id":aid,"status":"NO_PROVIDER_SHA256"}
    path=RAW/f"{aid}.zip"
    for attempt in range(3):
        try:
            # The signed storage URL is used without Authorization or cookies.
            try:
                response=api(f"/actions/artifacts/{aid}/zip")
            except urllib.error.HTTPError as e:
                if e.code not in (301,302,303,307,308):raise
                location=e.headers.get("Location","")
                parsed=urllib.parse.urlsplit(location)
                host=parsed.hostname or ""
                assert parsed.scheme=="https" and not parsed.username and not parsed.password
                assert host.endswith((".blob.core.windows.net",".actions.githubusercontent.com",".githubusercontent.com",".github.com")) or host=="github.com"
                response=opener.open(urllib.request.Request(location,headers={"User-Agent":"Lifeline-recovery-backup"}),timeout=120)
            digest=hashlib.sha256();count=0
            with response as res,path.open("wb") as out:
                while True:
                    data=res.read(1024*1024)
                    if not data:break
                    count+=len(data)
                    if count>a["size"]:raise ValueError("Size mismatch")
                    digest.update(data);out.write(data)
            if count!=a["size"] or "sha256:"+digest.hexdigest()!=expected:raise ValueError("Digest mismatch")
            return {"id":aid,"status":"VERIFIED","bytes":count,"sha256":digest.hexdigest()}
        except Exception:
            path.unlink(missing_ok=True)
            if attempt<2:time.sleep(2*(attempt+1))
    return {"id":aid,"status":"UNRECOVERED"}

with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    results=list(pool.map(download,rows))
(ROOT/"artifact-transfer-results.json").write_text(json.dumps(results,indent=2)+"\n")
good=[r for r in results if r["status"]=="VERIFIED"]
bad=[r for r in results if r["status"]!="VERIFIED"]
# Pack original ZIP bytes without extraction. Segments form one ZIP stream.
archive=ROOT/"ALL_RETAINED_ACTIONS_ARTIFACTS.zip"
with zipfile.ZipFile(archive,"w",zipfile.ZIP_STORED,allowZip64=True) as z:
    z.write(ROOT/"artifact-inventory.json","artifact-inventory.json")
    z.write(ROOT/"artifact-transfer-results.json","artifact-transfer-results.json")
    for r in good:z.write(RAW/f'{r["id"]}.zip',f'artifacts/{r["id"]}.zip')
whole=hashlib.sha256()
volumes=[]
with archive.open("rb") as f:
    i=0
    while True:
        data=f.read(CHUNK)
        if not data:break
        i+=1
        name=f"vault-part-{i:03d}.bin"
        (OUT/name).write_bytes(data)
        whole.update(data)
        volumes.append({"file":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()})
assert len(volumes)<=80
summary={"classification":"ARTIFACT_VAULT_NOT_RELEASE","inventory_count":len(rows),"verified_count":len(good),"unrecovered":bad,"verified_bytes":sum(x["bytes"] for x in good),"archive_bytes":archive.stat().st_size,"archive_sha256":whole.hexdigest(),"parts":volumes,"source_history_separate":True,"release_authorized":False}
(ROOT/"vault-manifest.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps({k:v for k,v in summary.items() if k!="parts"}),flush=True)
# Preserve partial results, but never claim completeness if anything was lost.
(ROOT/"vault-status.txt").write_text("COMPLETE\n" if not bad else "INCOMPLETE\n")
