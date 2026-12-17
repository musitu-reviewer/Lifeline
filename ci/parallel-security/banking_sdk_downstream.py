"""Scoped downstream SDK package candidate; no force/resolutions or release admission."""
import base64,hashlib,json,os,pathlib,subprocess,tarfile,tempfile,urllib.request
ROOT=pathlib.Path("/work/bench/apps/erpnext/banking")
OUT=pathlib.Path("/work/node-bench-evidence")
SOURCE="1.17.1"
VERSION="1.17.1-lifeline.1"
URL="https://registry.npmjs.org/frappe-react-sdk/1.17.1"
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def acquire():
    with urllib.request.urlopen(URL,timeout=60) as r:
        require(r.geturl()==URL,"Unexpected registry redirect")
        m=json.loads(r.read(8*1024*1024))
    require(m["name"]=="frappe-react-sdk" and m["version"]==SOURCE and not m.get("deprecated"),"Unexpected SDK source")
    d=m["dist"];url=d["tarball"]
    require(url=="https://registry.npmjs.org/frappe-react-sdk/-/frappe-react-sdk-1.17.1.tgz","Unexpected archive URL")
    with urllib.request.urlopen(url,timeout=60) as r:
        require(r.geturl()==url,"Unexpected archive redirect")
        raw=r.read(32*1024*1024+1)
    require(len(raw)<=32*1024*1024 and "sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode()==d["integrity"] and hashlib.sha1(raw).hexdigest()==d["shasum"],"Source archive integrity differs")
    # The actual upstream published package is the source of this isolated
    # candidate. Do not install any other package or execute lifecycle hooks.
    local=ROOT/"lifeline-sdk-source"
    require(not local.exists(),"Unexpected existing local package")
    local.mkdir()
    archive=OUT/"banking-sdk-original.tgz";archive.write_bytes(raw)
    with tarfile.open(archive) as t:
        members=t.getmembers()
        require(all(x.name=="package" or x.name.startswith("package/") for x in members),"Unexpected archive root")
        require(all(x.isfile() or x.isdir() for x in members),"Unexpected archive member type")
        t.extractall(local,filter="data")
    pkg=local/"package"; manifest=pkg/"package.json"
    doc=json.loads(manifest.read_text())
    require(doc["name"]=="frappe-react-sdk" and doc["version"]==SOURCE and doc["dependencies"]["socket.io-client"]=="4.7.1","Publisher source contract differs")
    before={str(p.relative_to(pkg)):sha(p) for p in pkg.rglob("*") if p.is_file()}
    require(any(p.name.lower().startswith("license") for p in pkg.iterdir()),"Publisher license must be retained")
    doc["version"]=VERSION;doc["dependencies"]["socket.io-client"]="4.8.4"
    manifest.write_text(json.dumps(doc,indent=2)+"\n")
    after={str(p.relative_to(pkg)):sha(p) for p in pkg.rglob("*") if p.is_file()}
    require(before.keys()==after.keys() and [k for k in before if before[k]!=after[k]]==["package.json"],"Unexpected downstream source drift")
    root_manifest=ROOT/"package.json"
    rd=json.loads(root_manifest.read_text())
    require(rd["dependencies"]["frappe-react-sdk"]=="^1.17.1","Unexpected root dependency")
    rd["dependencies"]["frappe-react-sdk"]="file:./lifeline-sdk-source/package"
    root_manifest.write_text(json.dumps(rd,indent=2)+"\n")
    report={"classification":"SCOPED_DOWNSTREAM_BANKING_SDK_CANDIDATE","source_version":SOURCE,"candidate_version":VERSION,"source_archive_sha256":sha(archive),"source_archive_integrity":d["integrity"],"before":before,"after":after,"changed_files":["package.json"],"publisher_code_unchanged":True,"socket_io_version":"4.8.4","independent_review":"REQUIRED","native_banking_acceptance":"NOT_RUN","release_authorized":False}
    (OUT/"banking-sdk-downstream.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"classification":report["classification"],"source_files":len(before),"changed_files":report["changed_files"],"candidate_version":VERSION,"source_archive_sha256":report["source_archive_sha256"],"release_authorized":False}))
if __name__=="__main__":
    require(os.getuid()!=0,"Nonroot trial required")
    acquire()
