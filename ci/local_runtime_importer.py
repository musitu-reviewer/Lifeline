"""Internal offline staging importer; never a production installer.
Use a dedicated, idle local Docker daemon and an independently verified receipt.
No network fetch, archive upload, container start, or live application admission.
"""
import argparse,hashlib,json,os,pathlib,re,shutil,stat,subprocess,tarfile,zipfile
from archive_handoff import private_directory
from verify_delivery_image_archive import verify_stream
from stage_delivery_candidate import NAMES
from b2_runtime_pair import CLASS,MAX_PACKAGE,HASH,IMAGE
from b2_storage_preflight import require

def tags_for(stream):
    stream.seek(0)
    with tarfile.open(fileobj=stream,mode="r|gz") as t:
        for m in t:
            if m.name=="manifest.json":
                require(m.isfile() and 0<m.size<=8*1024*1024,"Invalid Docker manifest")
                data=json.load(t.extractfile(m))
                require(isinstance(data,list) and len(data)==1,"Exactly one saved image required")
                tags=data[0].get("RepoTags")
                require(isinstance(tags,list) and len(tags)==1 and isinstance(tags[0],str) and re.fullmatch(r"lifeline-[a-z0-9-]+:qualification",tags[0]),"Only one scoped local qualification tag admitted")
                return set(tags)
    raise ValueError("Docker manifest absent")

def _inspect(package,receipt):
    require(receipt.get("classification")==CLASS and receipt.get("encrypted_backup")==receipt.get("remote_archive_readback")=="PASS" and receipt.get("release_authorized") is False,"Authenticated retained receipt required")
    size=receipt.get("package_bytes");sha=receipt.get("package_sha256");images=[receipt.get("app_image_id"),receipt.get("model_image_id")]
    require(type(size) is int and 0<size<=MAX_PACKAGE and isinstance(sha,str) and HASH.fullmatch(sha) and isinstance(receipt.get("snapshot_id"),str) and HASH.fullmatch(receipt["snapshot_id"]) and all(isinstance(i,str) and IMAGE.fullmatch(i) for i in images) and images[0]!=images[1],"Invalid retained identity")
    require(os.fstat(package.fileno()).st_size==size and hashlib.file_digest(package,"sha256").hexdigest()==sha,"Local archive differs from retained receipt")
    package.seek(0); tags=set()
    with zipfile.ZipFile(package) as z:
        require(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(NAMES)|{"candidate-manifest.json"},"Unexpected package inventory")
        require(z.getinfo("candidate-manifest.json").file_size<=65536,"Invalid package manifest bound")
        m=json.loads(z.read("candidate-manifest.json"))
        require(m.get("classification")=="INTERNAL_CANDIDATE_NOT_FOR_DISTRIBUTION" and m.get("release_authorized") is False and m.get("redistribution_authorized") is False and [m.get("app_image_id"),m.get("model_image_id")]==images,"Unexpected archive scope")
        records=m.get("files")
        require(isinstance(records,dict) and set(records)==set(NAMES) and {n:records[n] for n in NAMES[:2]}==receipt.get("archive_files"),"Unexpected member identity")
        for n in NAMES:
            r=records[n]
            require(type(r.get("bytes")) is int and r["bytes"]>0 and r["bytes"]==z.getinfo(n).file_size,"Member size differs")
            with z.open(n) as f:require(hashlib.file_digest(f,"sha256").hexdigest()==r.get("sha256"),"Member digest differs")
        for n,image in zip(NAMES[:2],images,strict=True):
            with z.open(n) as f:
                verify_stream(f,image)
                new=tags_for(f)
                require(not tags&new,"Duplicate runtime tag")
                tags.update(new)
    return images,tags

def open_private(path):
    p=pathlib.Path(path)
    private_directory(p.parent)
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        s=os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1,"Owner-only local package required")
        return os.fdopen(fd,"rb")
    except BaseException:
        os.close(fd);raise

def inspect_package(path,receipt):
    with open_private(path) as package:
        images,tags=_inspect(package,receipt)
    return {"classification":"SCOPED_LOCAL_PACKAGE_ADMISSION_NOT_RELEASE","archive_identity":"PASS_SCOPED","app_image_id":images[0],"model_image_id":images[1],"tags":sorted(tags),"package_sha256":receipt["package_sha256"],"release_authorized":False}

def import_pair(path,receipt,inventory,load):
    with open_private(path) as package:
        images,tags=_inspect(package,receipt)
        before=inventory()
        require(before["containers"]==before["volumes"]==0 and not set(images)&before["images"] and not tags&before["tags"],"Idle dedicated daemon with absent candidate IDs and tags required")
        with zipfile.ZipFile(package) as z:
            for n,image in zip(NAMES[:2],images,strict=True):
                with z.open(n) as stream:load(stream,image)
        after=inventory()
        require(after["images"]==before["images"]|set(images) and after["containers"]==after["volumes"]==0,"Unexpected daemon state after local import")
    return {"classification":"SCOPED_LOCAL_INTERNAL_RUNTIME_IMPORT_NOT_RELEASE","exact_reimport":"PASS_SCOPED","app_image_id":images[0],"model_image_id":images[1],"package_sha256":receipt["package_sha256"],"native_installation":"NOT_RUN","physical_host_acceptance":"NOT_RUN","release_authorized":False}

def docker(*args):
    return ["docker","--host","unix:///var/run/docker.sock",*args]
def invoke(*args):
    p=subprocess.run(docker(*args),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=60,text=True)
    return p.stdout.splitlines()
def inventory():
    require(invoke("info","--format","{{.OSType}} {{.Architecture}}")==["linux x86_64"],"Local Linux amd64 Docker daemon required")
    rows=invoke("image","ls","-a","--no-trunc","--format","{{.ID}} {{.Repository}}:{{.Tag}}")
    images=set();tags=set()
    for line in rows:
        image,tag=line.split(" ",1);images.add(image);tags.add(tag)
    return {"images":images,"tags":tags,"containers":len(invoke("container","ls","-aq")),"volumes":len(invoke("volume","ls","-q"))}
def load(stream,image):
    # Docker accepts gzip-compressed save streams. No shell, extraction, or pull.
    with subprocess.Popen(docker("image","load","--quiet"),stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as p:
        try:
            shutil.copyfileobj(stream,p.stdin,1024*1024);p.stdin.close()
            require(p.wait(timeout=1800)==0,"Docker load failed; inspect dedicated staging daemon locally")
        except BaseException:
            p.kill();p.wait();raise
    require(invoke("image","inspect","--format","{{.Id}}",image)==[image],"Imported image differs")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=pathlib.Path);parser.add_argument("receipt",type=pathlib.Path)
    parser.add_argument("--import-internal-into-dedicated-daemon",action="store_true")
    a=parser.parse_args()
    require(a.receipt.is_file() and not a.receipt.is_symlink() and 0<a.receipt.stat().st_size<=65536,"Bounded receipt required")
    r=json.loads(a.receipt.read_bytes())
    require(r.get("snapshot_id")=="035dd915006f4226353e7c12726c82b91d0b580233ca77f7365c440f0d4c7dd3" and r.get("package_sha256")=="8df4a49ec0153d57b25d9df8a43c23810449e283ae7ba3277c1999cd3aa33142" and r.get("package_bytes")==5092513841 and r.get("app_image_id")=="sha256:09641d8baef86c57e0695e6d67c0dc1c4131f08025c13b1160b8a05b4d25f5b1" and r.get("model_image_id")=="sha256:0f7dca82300f99097e0a9bb88a041a096698c3d5efaf2f98c0908b0bd2f18b58","Only preserved retained baseline admitted by CLI")
    if a.import_internal_into_dedicated_daemon:
        require(not os.environ.get("DOCKER_HOST") and not os.environ.get("DOCKER_CONTEXT"),"Unset remote Docker context before local staging")
        result=import_pair(a.package,r,inventory,load)
    else:result=inspect_package(a.package,r)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,OSError,TypeError,zipfile.BadZipFile,tarfile.TarError,subprocess.SubprocessError):
        raise SystemExit("Internal import refused; inspect private archive or staging daemon locally")
