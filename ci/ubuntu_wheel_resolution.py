"""Resolve and verify exact publisher-version wheels for the real Ubuntu interpreter.
Only authenticated PyPI JSON and files.pythonhosted.org; no source execution.
"""
import concurrent.futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from packaging.specifiers import SpecifierSet
from packaging.tags import sys_tags
from packaging.utils import canonicalize_name,parse_wheel_filename
from packaging.version import Version

OUT=Path("wheel-evidence")
MAX_METADATA=16*1024*1024
MAX_WHEEL=256*1024*1024
MAX_TOTAL=2*1024*1024*1024
TAGS={t:i for i,t in enumerate(sys_tags())}
PYTHON=Version(".".join(map(str,sys.version_info[:3])))
HEX=re.compile(r"[0-9a-f]{64}\Z")

def request(url,host):
    p=urllib.parse.urlsplit(url)
    if p.scheme!="https" or p.hostname!=host or p.username or p.password or p.port not in (None,443):
        raise ValueError("Unexpected package provenance host")
    r=urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Lifeline-qualified-wheel-recovery/1"}),timeout=45)
    final=urllib.parse.urlsplit(r.geturl())
    if final.scheme!="https" or final.hostname!=host: r.close();raise ValueError("Unexpected package redirect")
    return r

def select(row):
    name,version=row["name"],row["version"]
    if row["origin"]!="REGISTRY_OR_UNKNOWN":
        return {**row,"status":"SOURCE_PROVENANCE_REQUIRED"}
    try:
        url="https://pypi.org/pypi/"+urllib.parse.quote(name,safe="")+"/"+urllib.parse.quote(version,safe="")+"/json"
        # Retry only transient transport failures; validate every recovered
        # response exactly as before. Permanent errors and identity mismatches
        # remain fail-closed and are not retried.
        for attempt in range(1,5):
            try:
                with request(url,"pypi.org") as r:
                    raw=r.read(MAX_METADATA+1)
                break
            except urllib.error.HTTPError as e:
                if e.code not in (408,429,500,502,503,504) or attempt==4:raise
            except (urllib.error.URLError,TimeoutError,ConnectionError,http.client.IncompleteRead):
                if attempt==4:raise
            time.sleep(min(2**attempt,8))
        if len(raw)>MAX_METADATA: raise ValueError("PyPI metadata too large")
        data=json.loads(raw)
        if canonicalize_name(data["info"]["name"])!=name or Version(data["info"]["version"])!=Version(version):
            raise ValueError("PyPI identity mismatch")
        candidates=[]
        for f in data["urls"]:
            if f.get("packagetype")!="bdist_wheel" or f.get("yanked"): continue
            fname=f["filename"]
            n,v,_,tags=parse_wheel_filename(fname)
            if n!=name or v!=Version(version): continue
            hits=[TAGS[t] for t in tags if t in TAGS]
            if not hits: continue
            spec=f.get("requires_python") or data["info"].get("requires_python") or ""
            if spec and not SpecifierSet(spec).contains(PYTHON,prereleases=True): continue
            digest=f["digests"]["sha256"];size=f["size"]
            if not HEX.fullmatch(digest) or not 0<size<=MAX_WHEEL: continue
            candidates.append((min(hits),fname,digest,size,f["url"]))
        if not candidates:
            return {**row,"status":"NO_COMPATIBLE_NONYANKED_WHEEL","sdist_available":any(x.get("packagetype")=="sdist" for x in data["urls"])}
        _,filename,digest,size,url=sorted(candidates)[0]
        return {**row,"status":"SELECTED","filename":filename,"sha256":digest,"size":size,"url":url}
    except Exception as e:
        return {**row,"status":"METADATA_ERROR","error":type(e).__name__}

def verify(row):
    if row["status"]!="SELECTED":return row
    try:
        target=OUT/"wheels"/row["filename"]
        if target.parent!=OUT/"wheels" or not target.name.endswith(".whl"):raise ValueError("Unsafe wheel path")
        if target.exists() or target.is_symlink():raise ValueError("Unexpected preexisting wheel")
        # Retry only transient transport failures. Every attempt starts with an
        # empty private temporary file; no partially downloaded wheel is admitted.
        for attempt in range(1,5):
            h=hashlib.sha256();size=0
            partial=None
            try:
                with tempfile.NamedTemporaryFile(dir=target.parent,prefix=".wheel-",delete=False) as dest:
                    partial=Path(dest.name)
                    with request(row["url"],"files.pythonhosted.org") as stream:
                        while chunk:=stream.read(1024*1024):
                            size+=len(chunk)
                            if size>row["size"]:raise ValueError("Wheel exceeds declared size")
                            h.update(chunk);dest.write(chunk)
                if size!=row["size"] or h.hexdigest()!=row["sha256"]:raise ValueError("Wheel digest mismatch")
                # Atomic, no-overwrite publication of independently verified bytes.
                os.link(partial,target)
                return {**row,"status":"WHEEL_BYTES_VERIFIED","download_attempts":attempt}
            except urllib.error.HTTPError as e:
                if e.code not in (408,429,500,502,503,504) or attempt==4:raise
            except (urllib.error.URLError,TimeoutError,ConnectionError,http.client.IncompleteRead):
                if attempt==4:raise
            finally:
                if partial is not None:partial.unlink(missing_ok=True)
            time.sleep(min(2**attempt,8))
    except Exception as e:
        return {**row,"status":"WHEEL_VERIFICATION_FAILED","error":type(e).__name__}

def main():
    OUT.mkdir(exist_ok=True)
    (OUT/"wheels").mkdir(exist_ok=True)
    raw=Path("publisher-lock/lock.json").read_bytes()
    lock=json.loads(raw)
    if lock.get("classification")!="EXACT_PUBLISHER_INSTALLED_VERSION_LOCK_NOT_ARTIFACT_IDENTITY" or not 100<=len(lock["packages"])<=500:
        raise ValueError("Exact publisher lock required")
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        selected=list(pool.map(select,lock["packages"]))
    total=sum(x["size"] for x in selected if x["status"]=="SELECTED")
    if total>MAX_TOTAL: raise ValueError("Qualified wheel download size limit exceeded")
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results=list(pool.map(verify,selected))
    states={}
    for item in results: states[item["status"]]=states.get(item["status"],0)+1
    # Preserve hashes and explicit unresolved inputs. No source build is silently substituted.
    report={"classification":"UBUNTU_EXACT_VERSION_WHEEL_BYTE_VERIFICATION_ONLY","publisher_lock_sha256":hashlib.sha256(raw).hexdigest(),"python":sys.version,"states":states,"verified_bytes":sum(x["size"] for x in results if x["status"]=="WHEEL_BYTES_VERIFIED"),"results":results,"installed_application":"NOT_RUN","independent_scanners":"NOT_RUN","release_authorized":False}
    (OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    (OUT/"verified-requirements.txt").write_text("".join(f"{x['name']}=={x['version']} --hash=sha256:{x['sha256']}\n" for x in results if x["status"]=="WHEEL_BYTES_VERIFIED"))
    unresolved=[{k:x.get(k) for k in ("name","version","origin","status","sdist_available","error") if k in x} for x in results if x["status"]!="WHEEL_BYTES_VERIFIED"]
    print(json.dumps({"classification":report["classification"],"states":states,"verified_bytes":report["verified_bytes"],"unresolved":unresolved,"release_authorized":False},indent=2))
    # Local publisher apps are expected separate source inputs; all other gaps block this wheel stage.
    expected_source={"docopt","googlemaps","mysqlclient","plaid-python","pyqrcode","rauth"}
    expected_direct={"frappe","erpnext","frappe-flow","gunicorn","pypika"}
    actual_source={x["name"] for x in results if x["status"]=="NO_COMPATIBLE_NONYANKED_WHEEL"}
    actual_direct={x["name"] for x in results if x["status"]=="SOURCE_PROVENANCE_REQUIRED"}
    if actual_source!=expected_source or actual_direct!=expected_direct or any(x["status"] not in {"WHEEL_BYTES_VERIFIED","NO_COMPATIBLE_NONYANKED_WHEEL","SOURCE_PROVENANCE_REQUIRED"} for x in results):raise SystemExit("Unexpected dependency recovery gap")

if __name__=="__main__":main()
