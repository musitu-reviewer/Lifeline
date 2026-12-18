"""Explicit, auditable dependency migration from vulnerable orjson to meteorjson.

No scanner exclusions. Preserve the upstream consumer version identifiers,
record the local metadata delta, and require removal of the original native
extension before constructing any runtime layer.
"""
import base64
import csv
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys

VERSION="3.13.0"
COMPAT_VERSION="0.1.0"
CONSUMERS={"frappe","litellm"}

def require(ok,message):
    if not ok:raise ValueError(message)

def replace_requirement(raw):
    headers,sep,body=raw.partition(b"\n\n")
    require(sep==b"\n\n" and b"\r" not in headers,"Unexpected metadata encoding")
    lines=headers.split(b"\n")
    matches=[i for i,line in enumerate(lines) if re.match(rb"(?i)^Requires-Dist:\s*orjson(?=[\s<>=!~;\[(@]|$)",line)]
    require(len(matches)==1,"Expected exactly one explicit orjson dependency")
    i=matches[0]
    # LiteLLM's verified optional proxy dependency must remain optional.
    marker=b""
    if lines[i]==b"Requires-Dist: orjson>=3.11.6,<4.0 ; extra == 'proxy'":
        require(b"Name: litellm" in lines and b"Version: 1.103.2" in lines,"Unexpected optional dependency consumer")
        marker=b" ; extra == 'proxy'"
    else:
        require(re.fullmatch(rb"(?i)Requires-Dist: orjson(?:\s*\(?[<>=!~][0-9A-Za-z.,<>=!~*+ -]+\)?)?",lines[i]) is not None,"Unexpected conditional orjson dependency")
    require(i+1==len(lines) or not lines[i+1].startswith((b" ",b"\t")),"Unexpected folded requirement")
    lines[i]=b"Requires-Dist: meteorjson[orjson]==3.13.0"+marker
    return b"\n".join(lines)+sep+body

def sha(raw):return hashlib.sha256(raw).hexdigest()

def run(args):
    subprocess.run(args,check=True)

def acquire(root):
    import ubuntu_wheel_resolution as resolver
    dest=root/"meteorjson-transfer"
    dest.mkdir()
    (dest/"wheels").mkdir()
    resolver.OUT=dest
    results=[]
    for name,version in (("meteorjson",VERSION),("meteorjson-orjson",COMPAT_VERSION)):
        selected=resolver.select({"name":name,"version":version,"origin":"REGISTRY_OR_UNKNOWN"})
        result=resolver.verify(selected)
        require(result.get("status")=="WHEEL_BYTES_VERIFIED","Replacement wheel not verified: "+name)
        results.append(result)
    (dest/"report.json").write_text(json.dumps(results,indent=2)+"\n")

def update_metadata(path):
    before=path.read_bytes()
    after=replace_requirement(before)
    record=path.parent/"RECORD"
    rows=list(csv.reader(io.StringIO(record.read_text())))
    rel=path.parent.name+"/METADATA"
    hits=[r for r in rows if r and r[0]==rel]
    require(len(hits)==1 and len(hits[0])==3,"Metadata RECORD identity absent")
    expected="sha256="+base64.urlsafe_b64encode(hashlib.sha256(before).digest()).decode().rstrip("=")
    require(hits[0][1:]==[expected,str(len(before))],"Original metadata RECORD mismatch")
    hits[0][1:]=["sha256="+base64.urlsafe_b64encode(hashlib.sha256(after).digest()).decode().rstrip("="),str(len(after))]
    path.write_bytes(after)
    with record.open("w",newline="") as stream:csv.writer(stream).writerows(rows)
    return {"metadata_before_sha256":sha(before),"metadata_after_sha256":sha(after),"record_after_sha256":sha(record.read_bytes())}

def integrate(root):
    dest=root/"meteorjson-transfer"
    rows=json.loads((dest/"report.json").read_text())
    require(len(rows)==2 and {r["name"]:r["version"] for r in rows}=={"meteorjson":VERSION,"meteorjson-orjson":COMPAT_VERSION},"Unexpected replacement inventory")
    paths=[]
    for row in rows:
        require(row["status"]=="WHEEL_BYTES_VERIFIED" and pathlib.Path(row["filename"]).name==row["filename"],"Unverified replacement")
        p=dest/"wheels"/row["filename"]
        require(p.is_file() and not p.is_symlink() and p.stat().st_size==row["size"] and sha(p.read_bytes())==row["sha256"],"Replacement wheel digest mismatch")
        paths.append(p.as_uri()+" --hash=sha256:"+row["sha256"]+"\n")
    req=dest/"requirements.txt";req.write_text("".join(paths))
    py=str(root/"qualified-venv/bin/python")
    site=root/"qualified-venv/lib/python3.14/site-packages"
    require(site.is_dir() and site.resolve()==site,"Unexpected target environment")
    code='import importlib.metadata as m,json;print(json.dumps(sorted((d.metadata["Name"].lower().replace("_","-"),d.version) for d in m.distributions())))'
    before=dict(json.loads(subprocess.check_output([py,"-c",code])))
    require(before.get("orjson")=="3.11.9" and "meteorjson" not in before and "meteorjson-orjson" not in before,"Unexpected legacy inventory")
    changes={}
    for p in sorted(site.glob("*.dist-info/METADATA")):
        raw=p.read_bytes().partition(b"\n\n")[0]
        if not re.search(rb"(?im)^Requires-Dist:\s*orjson(?=[\s<>=!~;\[(@]|$)",raw):continue
        name=re.search(rb"(?im)^Name: ([^\n]+)$",raw)
        require(name is not None,"Consumer identity absent")
        name=name[1].decode().lower()
        require(name in CONSUMERS and name not in changes,"Unexpected orjson consumer: "+name)
        changes[name]=update_metadata(p)
    require(set(changes)==CONSUMERS,"Expected consumer inventory differs")
    # Update the retained Frappe source dependency declaration as well as its
    # installed metadata. No unrelated dependencies are changed.
    source=root/"bench/apps/frappe/pyproject.toml"
    old=source.read_bytes()
    new,n=re.subn(rb'(?m)^([ \t]+)"orjson[^"\n]*",([ \t]*)$',rb'\1"meteorjson[orjson]==3.13.0",\2',old)
    require(n==1,"Expected one Frappe source dependency")
    import tomllib
    prev=tomllib.loads(old.decode())["project"]["dependencies"]
    nxt=tomllib.loads(new.decode())["project"]["dependencies"]
    require(len(prev)==len(nxt) and sum(a!=b for a,b in zip(prev,nxt,strict=True))==1,"Unrelated Frappe dependency change")
    source.write_bytes(new)
    run([py,"-m","pip","--isolated","uninstall","-y","orjson"])
    require(not list(site.glob("orjson-*.dist-info")) and not (site/"orjson").exists(),"Legacy package remains before replacement")
    run([py,"-m","pip","--isolated","install","--no-index","--no-deps","--require-hashes","-r",str(req)])
    run([py,"-m","pip","check"])
    after=dict(json.loads(subprocess.check_output([py,"-c",code])))
    expected=dict(before);del expected["orjson"];expected.update({"meteorjson":VERSION,"meteorjson-orjson":COMPAT_VERSION})
    require(after==expected,"Unapproved dependency inventory drift")
    require(not list(site.glob("orjson-*.dist-info")) and not list(site.rglob("orjson*.so")),"Original native orjson distribution remains")
    run([py,"-c",'import orjson,meteorjson,frappe,litellm; x={"a":[1,True,None],"b":"sample"}; assert orjson.loads(orjson.dumps(x))==meteorjson.loads(meteorjson.dumps(x))==x; assert orjson.dumps(x)==meteorjson.dumps(x)'])
    report={"classification":"SCOPED_EXPLICIT_ORJSON_RETIREMENT_NOT_RELEASE","removed_distribution":"orjson==3.11.9","replacement_distributions":{"meteorjson":VERSION,"meteorjson-orjson":COMPAT_VERSION},"verified_wheels":{r["name"]:r["sha256"] for r in rows},"consumer_metadata_deltas":changes,"frappe_source_before_sha256":sha(old),"frappe_source_after_sha256":sha(new),"pip_check":"PASS","legacy_native_extension_absent":True,"other_distribution_versions_unchanged":True,"scanner_exclusions":False,"full_runtime_scan":"NOT_RUN","release_authorized":False}
    (root/"orjson-retirement.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,sort_keys=True))

if __name__=="__main__":
    require(len(sys.argv)==2 and sys.argv[1] in ("acquire","integrate"),"Expected exact operation")
    (acquire if sys.argv[1]=="acquire" else integrate)(pathlib.Path("/work"))
