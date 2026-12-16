"""Consolidate same-pipeline scoped evidence; never authorize production release."""
import hashlib
import json
import os
from pathlib import Path
import re

COUNTS = {'Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry','Lifeline Stay','Lifeline Command','Lifeline Receipt Intent','Lifeline Shift','Lifeline Shift Payment','Lifeline Alert'}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def collect(root, commit, pipeline):
    require(re.fullmatch(r'[0-9a-f]{40}',commit) and re.fullmatch(r'[1-9][0-9]*',pipeline),'Exact commit and pipeline required')
    artifacts = {}
    def read(name):
        path = root / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root.resolve()),'Missing or unsafe evidence: '+name)
        raw=path.read_bytes()
        require(bool(raw),'Empty evidence: '+name)
        artifacts[name]=hashlib.sha256(raw).hexdigest()
        return raw.decode('utf-8')
    def report(name, classification, release=True):
        r=json.loads(read(name))
        require(isinstance(r,dict) and r.get('classification')==classification,'Wrong scope: '+name)
        if release:
            require(r.get('release_authorized') is False,'Unexpected release claim: '+name)
        return r
    source=report('foundation-evidence/source-integrity.json','RECOVERED_SOURCE_INTEGRITY_AND_STATIC_PARSE_ONLY')
    require(source.get('source_files_verified')==68,'Incomplete source evidence')
    p0=report('foundation-evidence/p0-dual-scan-summary.json','SCOPED_UBUNTU_INSTALLED_PACKAGE_METADATA_DUAL_SCAN')
    require(p0.get('scope_pass') is True and p0.get('native_functions_pass') is True and p0.get('ignored_records')==0 and p0.get('missing')=={'trivy':[],'syft_grype_input':[]} and p0.get('p0_severe_findings')=={'trivy':[],'grype':[]},'P0 evidence does not pass its scope')
    lock=report('foundation-evidence/native-image-lock.json','PUBLISHER_IMAGE_MANIFEST_LOCK_ONLY')
    images=lock.get('images',{})
    require(set(images)=={'erpnext','mariadb','redis'} and all(x.get('platform')=='linux/amd64' and re.fullmatch(r'sha256:[0-9a-f]{64}',x.get('manifest_digest','')) for x in images.values()),'Incomplete image lock')
    native=report('native-evidence/scope.json','SCOPED_NATIVE_SYNTHETIC_BASELINE')
    require(native.get('full_browser')=='NOT_RUN' and native.get('independent_scanners')=='NOT_RUN','Unexpected native baseline scope')
    replay=report('native-evidence/durability-replay.json','SYNTHETIC_NATIVE_RESTART_REPLAY')
    require(replay.get('identical_replays')==100 and replay.get('duplicate_records')==0,'Native replay evidence insufficient')
    for phase in ('before-counts','after-smoke-counts','after-tenders-counts'):
        r=report('native-evidence/'+phase+'.json','INDEPENDENT_CONNECTION_ROLLBACK_READBACK',False)
        counts=r.get('counts',{})
        require(set(counts)==COUNTS and all(type(v) is int and v==0 for v in counts.values()),'Native rollback readback failed: '+phase)
    pdf=report('pdf-evidence/report.json','ACTUAL_PDF_EXTRACTION_REGRESSION_ONLY')
    expected={'equal':True,'amount_changed':False,'page_missing':False,'page_order_changed':False,'size_changed':False}
    cases=pdf.get('cases',{})
    require(set(cases)==set(expected) and all(cases[k].get('pass') is v for k,v in expected.items()) and pdf.get('production_renderer')=='NOT_RUN','PDF regression evidence incomplete')
    unit=read('foundation-evidence/unit-test.log')
    require(re.search(r'^Ran [1-9][0-9]* tests in ',unit,re.M) and unit.rstrip().endswith('\nOK'),'Unit tests not fully passing')
    client=read('client-evidence/node-test.log')
    summary={}
    for key in ('tests','pass','fail','cancelled','skipped','todo'):
        matches=re.findall(r'^# '+key+r' ([0-9]+)$',client,re.M)
        require(len(matches)==1,'Missing or ambiguous client result: '+key)
        summary[key]=int(matches[0])
    require(summary['tests']>=3 and summary['tests']==summary['pass'] and all(summary[k]==0 for k in ('fail','cancelled','skipped','todo')),'Client regression incomplete')
    return {'classification':'SCOPED_PIPELINE_EVIDENCE_ONLY','commit':commit,'pipeline':pipeline,'scope_pass':True,'artifacts':artifacts,'full_browser':'NOT_RUN','full_runtime_scan':'NOT_RUN','production_renderer':'NOT_RUN','production_release':'NOT_AUTHORIZED','release_authorized':False}

if __name__=='__main__':
    result=collect(Path.cwd(),os.environ['CI_COMMIT_SHA'],os.environ['CI_PIPELINE_ID'])
    out=Path('candidate-evidence');out.mkdir(exist_ok=True)
    (out/'scoped-candidate.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
