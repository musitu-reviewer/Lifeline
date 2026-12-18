"""Compare isolated guest mount userspace to exact-image SBOM file digests.
Does not assert complete image or deployment-host kernel equivalence.
"""
import hashlib,json,pathlib,re,sys
from collect_release_dossier import require
BINARIES=("mount","umount","findmnt","unshare")
HASH=re.compile("[0-9a-f]{64}")
def path_ok(p):
    return isinstance(p,str) and re.fullmatch(r"/(?:usr/)?(?:bin|lib(?:64)?)(?:/[A-Za-z0-9_.+\-]+)+",p) is not None and all(x not in (".","..") for x in pathlib.PurePosixPath(p).parts)
def verify(sbom,image,rows):
    require(re.fullmatch(r"sha256:[0-9a-f]{64}",image) and sbom.get("source",{}).get("type")=="image" and sbom["source"]["metadata"].get("imageID")==image,"Unexpected source image")
    require(isinstance(rows,list) and 12<=len(rows)<=256,"Incomplete bounded closure")
    index={}
    for f in sbom["files"]:
        p=f["location"]["path"]
        if f.get("metadata",{}).get("type")!="RegularFile":continue
        hashes=[x["value"] for x in f.get("digests",[]) if x["algorithm"]=="sha256"]
        if len(hashes)!=1:continue
        index.setdefault(p,[]).append((hashes[0],f["metadata"]["size"]))
    seen=set();by={b:[] for b in BINARIES};destinations={}
    for row in rows:
        require(set(row)=={"binary","source","guest","sha256","bytes"},"Malformed closure record")
        b,s,g,h,n=(row[k] for k in ("binary","source","guest","sha256","bytes"))
        require(b in by and path_ok(s) and path_ok(g) and isinstance(h,str) and HASH.fullmatch(h) and type(n) is int and 0<n<=32*1024*1024,"Unexpected closure record")
        require((b,g) not in seen,"Duplicate guest closure record");seen.add((b,g))
        require(index.get(s)==[(h,n)],"Guest userspace differs from exact accepted image: "+s)
        require(g not in destinations or destinations[g]==(h,n),"Conflicting guest destination identity")
        destinations[g]=(h,n)
        by[b].append(row)
    for b,items in by.items():
        require(sum(r["source"]==r["guest"]=="/usr/bin/"+b for r in items)==1,"Required executable absent")
        require(any(pathlib.PurePosixPath(r["source"]).name=="libc.so.6" for r in items) and any(pathlib.PurePosixPath(r["source"]).name=="ld-linux-x86-64.so.2" for r in items),"Native loader or libc absent")
        require(all(r["guest"]=="/usr/bin/"+b or r["guest"].startswith(("/lib/","/lib64/","/usr/lib/","/usr/lib64/")) for r in items),"Unexpected guest path")
    return {"classification":"SCOPED_EXACT_RETAINED_MOUNT_USERSPACE_NOT_RELEASE","app_image_id":image,"userspace_identity":"PASS_SCOPED","binary_count":len(by),"closure_records":len(rows),"unique_guest_files":len(destinations),"guest_mount_execution":"NOT_RUN","full_image_same_candidate":"NOT_ESTABLISHED","physical_host":"NOT_ESTABLISHED","host_policy_changed":False,"release_authorized":False}

if __name__=="__main__":
    try:
        require(len(sys.argv)==4,"Expected accepted SBOM, guest closure TSV, output")
        data=pathlib.Path(sys.argv[1]).read_bytes()
        require(hashlib.sha256(data).hexdigest()=="2e8c3c6ffa42518ade94647aa181d0ced1826a2e199055d86e58235288b10302","Accepted SBOM identity differs")
        rows=[]
        for line in pathlib.Path(sys.argv[2]).read_text().splitlines():
            b,s,g,h,n=line.split("\t")
            rows.append(dict(binary=b,source=s,guest=g,sha256=h,bytes=int(n)))
        result=verify(json.loads(data),"sha256:09641d8baef86c57e0695e6d67c0dc1c4131f08025c13b1160b8a05b4d25f5b1",rows)
        result["source_sbom_sha256"]=hashlib.sha256(data).hexdigest()
        pathlib.Path(sys.argv[3]).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        print(json.dumps(result,sort_keys=True))
    except (ValueError,KeyError,OSError,TypeError):
        raise SystemExit("Exact mount userspace identity refused")
