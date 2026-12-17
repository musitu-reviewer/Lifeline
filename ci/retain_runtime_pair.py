"""Controlled-host encrypted retention of an already qualified internal runtime pair.

Use a preinitialized private local restic repository and an externally
custodied password file. No credentials, plaintext images or package bytes
are uploaded by this tool. Same-host readback does not establish off-host
custody or production authorization.
"""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile
from stage_delivery_candidate import stage, NAMES
from verify_delivery_image_archive import verify_stream

def require(ok,msg):
    if not ok: raise ValueError(msg)

def private(path,kind):
    path=pathlib.Path(path)
    require(not path.is_symlink() and (path.is_dir() if kind=='dir' else path.is_file()),'Private local input absent')
    require(path.stat().st_uid==os.getuid() and path.stat().st_mode & 0o077==0,'Private input permissions required')
    return path.resolve()

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def retain(inputs,repository,password_file):
    inputs=private(inputs,'dir')
    repo=private(repository,'dir')
    key=private(password_file,'file')
    require((repo/'config').is_file() and not (repo/'config').is_symlink(),'Preinitialized private restic repository required')
    require(not key.is_relative_to(repo) and not key.is_relative_to(inputs)
            and not repo.is_relative_to(inputs) and not inputs.is_relative_to(repo),
            'Archive, key and repository locations must be separate')
    with tempfile.TemporaryDirectory(prefix='lifeline-private-retention-') as d:
        scratch=pathlib.Path(d)
        package=scratch/'internal-pair.zip'
        manifest=stage(inputs,package)
        expected=digest(package)
        env={'PATH':os.environ['PATH'],'HOME':str(scratch),'RESTIC_REPOSITORY':str(repo),'RESTIC_PASSWORD_FILE':str(key)}
        def command(*args):
            try:
                r=subprocess.run(['restic','--no-cache',*args],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=14400)
            except (OSError,subprocess.TimeoutExpired) as exc:
                raise ValueError('Private backup engine unavailable or timed out') from exc
            require(r.returncode==0,'Private backup or authenticated restore refused')
            return r.stdout
        # Authentication check before writing a new snapshot.
        command('cat','config')
        raw=command('backup','--json','--tag','lifeline-runtime-pair','--',str(package))
        summaries=[row for row in map(json.loads,raw.splitlines()) if row.get('message_type')=='summary']
        require(len(summaries)==1,'Backup summary absent')
        snapshot=summaries[0].get('snapshot_id')
        require(isinstance(snapshot,str) and re.fullmatch(r'[0-9a-f]{64}',snapshot),'Snapshot identity absent')
        require((repo/'snapshots'/snapshot).is_file(),'Encrypted snapshot object absent')
        restore=scratch/'restore';restore.mkdir(mode=0o700)
        command('restore',snapshot,'--target',str(restore),'--verify')
        restored=restore/package.relative_to('/')
        require(restored.is_file() and not restored.is_symlink() and digest(restored)==expected,'Restored package bytes differ')
        with zipfile.ZipFile(restored) as z:
            for name,image in zip(NAMES[:2],(manifest['app_image_id'],manifest['model_image_id']),strict=True):
                with z.open(name) as f:
                    verify_stream(f,image)
        return {'classification':'SCOPED_ENCRYPTED_RUNTIME_PAIR_RETENTION_NOT_RELEASE',
                'snapshot_id':snapshot,'package_sha256':expected,'package_bytes':package.stat().st_size,
                'app_image_id':manifest['app_image_id'],'model_image_id':manifest['model_image_id'],
                'archive_files':{name:manifest['files'][name] for name in NAMES[:2]},
                'encrypted_snapshot_readback':'PASS','restored_archive_bytes':'PASS',
                'independent_host':'NOT_RUN','permanent_offsite_retention':'NOT_ESTABLISHED',
                'production_key_custody':'NOT_RUN','release_authorized':False}

if __name__=='__main__':
    try:
        require(len(sys.argv)==4,'Usage: retain_runtime_pair.py INPUT_DIR PRIVATE_RESTIC_REPO PASSWORD_FILE')
        print(json.dumps(retain(*sys.argv[1:]),sort_keys=True))
    except (ValueError,OSError,KeyError,zipfile.BadZipFile) as exc:
        print('Private archive custody refused: '+str(exc),file=sys.stderr)
        raise SystemExit(1)
