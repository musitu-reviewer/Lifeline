"""Bounded synthetic attachment snapshot. Call only from the guarded recovery fixture."""
import base64,hashlib,os,pathlib,re
ROOTS=("public/files","private/files")
MAX_FILES=256
MAX_FILE=4*1024*1024
MAX_TOTAL=16*1024*1024
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def root_path(root):
    root=pathlib.Path(root)
    require(root.is_dir() and not root.is_symlink(),"Missing regular site root")
    root=root.resolve()
    for relative in ROOTS:
        p=root
        for part in relative.split("/"):
            p=p/part
            require(p.is_dir() and not p.is_symlink(),"Invalid attachment directory")
    return root
def relative_path(value):
    require(isinstance(value,str) and 1<=len(value)<=512 and "\\" not in value,"Invalid attachment path")
    parts=value.split("/")
    require(len(parts)>=3 and "/".join(parts[:2]) in ROOTS and all(
        p not in ("",".","..") and all(32<=ord(c)<127 for c in p) for p in parts),"Invalid attachment path")
    return pathlib.PurePosixPath(value)
def snapshot(root):
    root=root_path(root)
    rows=[];total=0
    for relative in ROOTS:
        base=root/relative
        for p in sorted(base.rglob("*")):
            require(not p.is_symlink(),"Symbolic links forbidden")
            if p.is_dir():continue
            require(p.is_file() and p.stat().st_nlink==1 and p.resolve().is_relative_to(base),"Invalid attachment file")
            rel=p.relative_to(root).as_posix();relative_path(rel)
            size=p.stat().st_size
            require(size<=MAX_FILE and len(rows)<MAX_FILES and total+size<=MAX_TOTAL,"Attachment size limit")
            with p.open("rb") as f:data=f.read(MAX_FILE+1)
            require(len(data)==size,"Attachment changed during snapshot")
            total+=size
            rows.append({"path":rel,"sha256":sha(data),"bytes":size,"data_b64":base64.b64encode(data).decode("ascii")})
    return sorted(rows,key=lambda row:row["path"])
def validated(rows):
    require(isinstance(rows,list) and len(rows)<=MAX_FILES,"Invalid attachment manifest")
    seen=set();total=0;out=[]
    for row in rows:
        require(isinstance(row,dict) and set(row)=={"path","sha256","bytes","data_b64"},"Invalid attachment record")
        rel=relative_path(row["path"])
        require(str(rel) not in seen and type(row["bytes"]) is int and 0<=row["bytes"]<=MAX_FILE and
                isinstance(row["sha256"],str) and re.fullmatch(r"[0-9a-f]{64}",row["sha256"]) and
                isinstance(row["data_b64"],str) and len(row["data_b64"])<=((MAX_FILE+2)//3)*4,"Invalid attachment record")
        try:data=base64.b64decode(row["data_b64"],validate=True)
        except (ValueError,TypeError) as e:raise ValueError("Invalid attachment encoding") from e
        total+=len(data)
        require(len(data)==row["bytes"] and sha(data)==row["sha256"] and total<=MAX_TOTAL,"Attachment digest mismatch")
        seen.add(str(rel));out.append((rel,data))
    return out
def prepare(root,rows):
    root=root_path(root);items=validated(rows)
    require(not snapshot(root),"Destination attachments are not empty")
    # Validate all paths and potential collisions before writing any bytes.
    paths={str(rel) for rel,data in items}
    for rel,data in items:
        for parent in rel.parents:
            require(str(parent) not in paths,"Attachment file/directory conflict")
        require(not (root/rel).exists(),"Attachment destination exists")
    return root,items
def restore(root,rows):
    root,items=prepare(root,rows)
    for rel,data in items:
        base=root/pathlib.PurePosixPath(*rel.parts[:2]);owner=base.stat()
        parent=root
        for part in rel.parts[:-1]:
            parent=parent/part
            if not parent.exists():
                parent.mkdir(mode=0o700 if rel.parts[0]=="private" else 0o755)
                if os.getuid()==0:os.chown(parent,owner.st_uid,owner.st_gid)
            require(parent.is_dir() and not parent.is_symlink(),"Invalid attachment parent")
        p=root/rel
        with p.open("xb") as f:
            os.fchmod(f.fileno(),0o600 if rel.parts[0]=="private" else 0o644)
            if os.getuid()==0:os.fchown(f.fileno(),owner.st_uid,owner.st_gid)
            f.write(data);f.flush();os.fsync(f.fileno())
    return verify(root,rows)
def verify(root,rows):
    validated(rows)
    require(snapshot(root)==sorted(rows,key=lambda row:row["path"]),"Restored attachment bytes differ")
    return len(rows)
def manifest_sha(rows):
    import json
    validated(rows)
    metadata=[{k:r[k] for k in ("path","sha256","bytes")} for r in sorted(rows,key=lambda row:row["path"])]
    return sha(json.dumps(metadata,sort_keys=True,separators=(",",":")).encode())
