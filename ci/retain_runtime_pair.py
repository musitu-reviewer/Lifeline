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
        package_bytes=package.stat().st_size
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
        package.unlink()  # Snapshot authenticated; avoid retaining an extra plaintext copy during recovery.
        restore=scratch/'restore';restore.mkdir(mode=0o700)
        command('restore',snapshot,'--target',str(restore),'--verify')
        restored=restore/package.relative_to('/')
        require(restored.is_file() and not restored.is_symlink() and digest(restored)==expected,'Restored package bytes differ')
        with zipfile.ZipFile(restored) as z:
            for name,image in zip(NAMES[:2],(manifest['app_image_id'],manifest['model_image_id']),strict=True):
                with z.open(name) as f:
                    verify_stream(f,image)
        return {'classification':'SCOPED_ENCRYPTED_RUNTIME_PAIR_RETENTION_NOT_RELEASE',
                'snapshot_id':snapshot,'package_sha256':expected,'package_bytes':package_bytes,
                'app_image_id':manifest['app_image_id'],'model_image_id':manifest['model_image_id'],
                'archive_files':{name:manifest['files'][name] for name in NAMES[:2]},
                'encrypted_snapshot_readback':'PASS','restored_archive_bytes':'PASS',
                'independent_host':'NOT_RUN','permanent_offsite_retention':'NOT_ESTABLISHED',
                'production_key_custody':'NOT_RUN','release_authorized':False}

def recover(repository,password_file,receipt,output):
    """Restore a previously retained internal package without original inputs.

    The receipt must come from independently preserved trusted evidence.
    This verifies recovery bytes, not custody provenance or runtime execution.
    """
    repo=private(repository,'dir')
    key=private(password_file,'file')
    output=pathlib.Path(output)
    parent=private(output.parent,'dir')
    output=parent/output.name
    require(not output.exists() and not output.is_symlink(),'Recovery output already exists')
    require(not key.is_relative_to(repo) and not key.is_relative_to(parent)
            and not parent.is_relative_to(repo) and not repo.is_relative_to(parent),
            'Recovery, key and repository locations must be separate')
    require((repo/'config').is_file() and not (repo/'config').is_symlink(),'Private restic repository required')
    require(isinstance(receipt,dict) and receipt.get('classification')=='SCOPED_ENCRYPTED_RUNTIME_PAIR_RETENTION_NOT_RELEASE'
            and receipt.get('encrypted_snapshot_readback')==receipt.get('restored_archive_bytes')=='PASS'
            and receipt.get('release_authorized') is False,'Unexpected retention receipt')
    snapshot=receipt.get('snapshot_id')
    expected=receipt.get('package_sha256')
    size=receipt.get('package_bytes')
    images=[receipt.get(k) for k in ('app_image_id','model_image_id')]
    require(isinstance(snapshot,str) and re.fullmatch(r'[0-9a-f]{64}',snapshot)
            and isinstance(expected,str) and re.fullmatch(r'[0-9a-f]{64}',expected)
            and type(size) is int and size>0
            and all(isinstance(i,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',i) for i in images)
            and images[0]!=images[1],'Invalid retention receipt identity')
    require((repo/'snapshots'/snapshot).is_file() and not (repo/'snapshots'/snapshot).is_symlink(),'Retained snapshot absent')
    with tempfile.TemporaryDirectory(prefix='.lifeline-recovery-',dir=parent) as d:
        scratch=pathlib.Path(d)
        env={'PATH':os.environ['PATH'],'HOME':str(scratch),'RESTIC_REPOSITORY':str(repo),'RESTIC_PASSWORD_FILE':str(key)}
        restore=scratch/'restore'; restore.mkdir(mode=0o700)
        try:
            r=subprocess.run(['restic','--no-cache','restore',snapshot,'--target',str(restore),'--verify'],
                             env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=14400)
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise ValueError('Private recovery engine unavailable or timed out') from exc
        require(r.returncode==0,'Authenticated snapshot restore refused')
        members=[]
        for item in restore.rglob('*'):
            require(not item.is_symlink(),'Unexpected linked recovery object')
            if item.is_dir(): continue
            require(item.is_file(),'Unexpected recovery object')
            members.append(item)
            require(len(members)<=1,'Unexpected extra snapshot file')
        require(len(members)==1 and members[0].name=='internal-pair.zip','Expected retained package absent')
        package=members[0]
        require(package.stat().st_size==size and digest(package)==expected,'Recovered package identity differs')
        with zipfile.ZipFile(package) as z:
            require(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(NAMES)|{'candidate-manifest.json'},'Unexpected package members')
            require(z.getinfo('candidate-manifest.json').file_size<=65536,'Invalid package manifest size')
            manifest=json.loads(z.read('candidate-manifest.json'))
            require(manifest.get('classification')=='INTERNAL_CANDIDATE_NOT_FOR_DISTRIBUTION'
                    and manifest.get('release_authorized') is False and manifest.get('redistribution_authorized') is False
                    and [manifest.get('app_image_id'),manifest.get('model_image_id')]==images,'Package manifest identity differs')
            records=manifest.get('files')
            require(isinstance(records,dict) and set(records)==set(NAMES)
                    and {n:records[n] for n in NAMES[:2]}==receipt.get('archive_files'),'Archive receipt differs')
            for name in NAMES:
                record=records[name]
                require(type(record.get('bytes')) is int and record['bytes']>0
                        and record['bytes']==z.getinfo(name).file_size,'Package member size differs')
                with z.open(name) as stream:
                    h=hashlib.file_digest(stream,'sha256').hexdigest()
                require(h==record.get('sha256'),'Package member digest differs')
            for name,image in zip(NAMES[:2],images,strict=True):
                with z.open(name) as stream: verify_stream(stream,image)
        package.chmod(0o600)
        with package.open('rb') as stream: os.fsync(stream.fileno())
        os.link(package,output)
        return {'classification':'SCOPED_RETAINED_RUNTIME_PAIR_RECOVERY_NOT_RELEASE',
                'snapshot_id':snapshot,'package_sha256':expected,'package_bytes':size,
                'app_image_id':images[0],'model_image_id':images[1],
                'restored_archive_bytes':'PASS','runtime_reimport':'NOT_RUN',
                'independent_host':'NOT_ESTABLISHED','independent_receipt_provenance':'NOT_VERIFIED',
                'release_authorized':False}

if __name__=='__main__':
    try:
        if len(sys.argv)==6 and sys.argv[1]=='recover':
            receipt=private(sys.argv[4],'file')
            require(receipt.stat().st_size<=65536,'Invalid receipt size')
            print(json.dumps(recover(sys.argv[2],sys.argv[3],json.loads(receipt.read_text()),sys.argv[5]),sort_keys=True))
        else:
            require(len(sys.argv)==4,'Usage: retain_runtime_pair.py INPUT_DIR PRIVATE_RESTIC_REPO PASSWORD_FILE | recover REPO PASSWORD_FILE RECEIPT OUTPUT_ZIP')
            print(json.dumps(retain(*sys.argv[1:]),sort_keys=True))
    except (ValueError,OSError,KeyError,zipfile.BadZipFile) as exc:
        print('Private archive custody refused: '+str(exc),file=sys.stderr)
        raise SystemExit(1)
