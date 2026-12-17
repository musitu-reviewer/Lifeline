"""Build a deterministic public-document preparation bundle, never a release."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

DOCUMENTS=(
    'specification/acceptance.json',
    'specification/ADMINISTRATOR_RUNTIME_RECOVERY_GUIDE.md',
    'specification/CUSTOMER_INSTALLATION_PREPARATION.md',
    'specification/RECEPTION_OPERATOR_ACCEPTANCE_GUIDE.md',
    'specification/PRODUCTION_KEY_CUSTODY_CEREMONY.md',
    'specification/RECOVERY_AND_RELEASE_GATES.md',
    'hardware/SITE_PREFLIGHT.md',
    'hardware/DEVICE_ACCEPTANCE.json',
    'recovery/phase1-shadow-risk-owner-acceptance-20261217.json',
)

def require(ok, message):
    if not ok: raise ValueError(message)

def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True)+'\n').encode()

def prepare(source, output, commit):
    source,output=Path(source),Path(output)
    require(re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}',commit), 'Expected immutable commit')
    require(source.is_dir() and not source.is_symlink(),'Invalid source')
    require(not output.exists() and not output.is_symlink(),'Output already exists')
    files={}
    for name in DOCUMENTS:
        path=source/name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(source.resolve()),'Missing or unsafe document: '+name)
        files[name]=path.read_bytes()
        require(files[name], 'Empty document: '+name)
    spec=json.loads(files['specification/acceptance.json'])
    gates={}
    for row in spec['gates']:
        k=row['id'];require(re.fullmatch(r'G\d+',k) and k not in gates,'Invalid or duplicate gate')
        gates[k]={'id':k,'requirement':row['requirement'],'status':'OPEN'}
    cases=[];seen=set()
    for row in spec['cases']:
        k=row['id'];require(re.fullmatch(r'[A-Z]+-\d+',k) and k not in seen and row['gate'] in gates,'Invalid, duplicate or unbound case')
        seen.add(k)
        cases.append({**{f:row[f] for f in ('id','gate','input','expected')},'status':'NOT_RUN','app_image_id':None,'model_image_id':None,'evidence_sha256':None,'private_evidence_reference':None,'reviewer':None,'reviewed_at':None})
    require(gates and cases and {r['gate'] for r in cases}==set(gates),'Missing gate coverage')
    files['acceptance-register.json']=encode({'classification':'BLANK_ACCEPTANCE_REGISTER_NOT_RELEASE','source_commit':commit,'release_authorized':False,'gates':list(gates.values()),'cases':cases})
    files['README.txt']=b'LIFELINE Hospitality V4 Phase 1: public documentation preparation only.\nNOT AN INSTALLER OR RELEASE. No runtime image, keys, private data or acceptance evidence included. All register rows require actual exact-build evidence and reviewer sign-off. Maintain completed evidence privately.\n'
    manifest={'classification':'PUBLIC_DOCUMENTATION_PREPARATION_NOT_RELEASE','source_commit':commit,'case_count':len(cases),'gate_count':len(gates),'release_authorized':False,'runtime_included':False,'files':{n:hashlib.sha256(v).hexdigest() for n,v in files.items()}}
    files['manifest.json']=encode(manifest)
    fd,tmp=tempfile.mkstemp(prefix='.handoff-',dir=output.parent);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED) as z:
            for name,data in sorted(files.items()):
                info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.external_attr=0o100644<<16
                z.writestr(info,data)
        with zipfile.ZipFile(tmp) as z:
            require(z.testzip() is None and set(z.namelist())==set(files),'Archive readback mismatch')
            require(all(z.read(n)==v for n,v in files.items()),'Archive content mismatch')
        os.link(tmp,output)
        return manifest
    finally:os.unlink(tmp)

if __name__=='__main__':
    require(len(sys.argv)==4,'Usage: prepare_phase1_handoff.py SOURCE OUTPUT COMMIT')
    source,output,commit=sys.argv[1:]
    require(subprocess.check_output(['git','-C',source,'rev-parse','HEAD'],text=True).strip()==commit,'Source revision mismatch')
    require(not subprocess.check_output(['git','-C',source,'status','--porcelain','--',*DOCUMENTS],text=True).strip(),'Source documents changed')
    print(json.dumps(prepare(source,output,commit),sort_keys=True))
