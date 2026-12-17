"""Private, explicit, local handoff of exact accepted rehearsal archive bytes.

No network, upload, key handling, or release authorization. A handoff
directory is staging only until the independent rehearsal receipt passes.
"""
import hashlib
import json
import os
import pathlib
import re
import stat
import sys
import tempfile
from verify_delivery_image_archive import verify_stream

ARCHIVES={'runtime-image.tar.gz','tari-image.tar.gz'}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def private_directory(path):
    p=pathlib.Path(path)
    require(p.is_absolute() and p.is_dir() and not p.is_symlink() and p.resolve()==p,'Explicit canonical local private directory required')
    s=p.stat()
    require(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700,'Private handoff requires owner-only directory')
    return p

def copy_archive(source,target,expected_sha,expected_size,image):
    source=pathlib.Path(source)
    target=private_directory(target)
    require(source.name in ARCHIVES and source.is_file() and not source.is_symlink(),'Unexpected archive source')
    require(isinstance(expected_sha,str) and re.fullmatch('[0-9a-f]{64}',expected_sha) and type(expected_size) is int and expected_size>0,'Invalid expected archive identity')
    destination=target/source.name
    require(not destination.exists() and not destination.is_symlink(),'Archive destination already exists')
    fd,tmp=tempfile.mkstemp(prefix='.archive-pending-',dir=target)
    try:
        h=hashlib.sha256();n=0
        with os.fdopen(fd,'wb') as out,source.open('rb') as inp:
            while chunk:=inp.read(1024*1024):
                n+=len(chunk)
                require(n<=expected_size,'Archive exceeds expected size')
                out.write(chunk);h.update(chunk)
            out.flush();os.fsync(out.fileno())
        require(n==expected_size and h.hexdigest()==expected_sha,'Archive handoff byte identity differs')
        with open(tmp,'rb') as inp: verify_stream(inp,image)
        try: os.link(tmp,destination)
        except FileExistsError: raise ValueError('Archive destination already exists') from None
        # Persist the directory entry before the calling rehearsal removes scratch.
        dirfd=os.open(target,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(dirfd)
        finally: os.close(dirfd)
        return {'classification':'SCOPED_PRIVATE_ARCHIVE_HANDOFF_NOT_RELEASE','name':source.name,'sha256':expected_sha,'bytes':expected_size,'image_id':image,'local_copy':'PASS','permanent_retention':'NOT_ESTABLISHED','release_authorized':False}
    finally:
        os.unlink(tmp)

if __name__=='__main__':
    if len(sys.argv)!=6: raise SystemExit('Expected source, private directory, SHA256, size, image ID')
    print(json.dumps(copy_archive(sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),sys.argv[5]),sort_keys=True))
