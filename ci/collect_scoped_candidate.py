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
    for phase in ('before-counts','after-native-smoke-counts','after-native-tenders-counts'):
        r=report('native-evidence/'+phase+'.json','INDEPENDENT_CONNECTION_ROLLBACK_READBACK',False)
        counts=r.get('counts',{})
        require(set(counts)==COUNTS and all(type(v) is int and v==0 for v in counts.values()),'Native rollback readback failed: '+phase)
    smoke=report('native-evidence/native-smoke.json','SYNTHETIC',False)
    require(smoke.get('rollback_requested') is True,'Cash rollback not requested')
    results=smoke.get('results',{})
    require(results.get('sequential_identical_payment_requests')==100 and results.get('duplicate_payments_or_receipts')==0,'Cash replay evidence incomplete')
    for key in ('room_replay','shift_and_receipt_intent','native_cash_replay','explicit_checkout_and_housekeeping'):
        require(results.get(key)=='PASS','Native smoke evidence missing: '+key)
    def identifier(value):
        return isinstance(value,str) and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}',value))
    def gl(row, kind, amount, outstanding=None):
        require(row.get('classification')=='SCOPED_SYNTHETIC_NATIVE_READBACK' and row.get('release_authorized') is False and row.get('doctype')==kind and row.get('company')=='LIFELINE SYNTHETIC' and identifier(row.get('voucher')),'Invalid native GL evidence')
        expected={'base_debit_minor':amount,'base_credit_minor':amount,'accounts':2}
        if outstanding is not None: expected['outstanding_minor']=outstanding
        require(row.get('result')==expected,'Native GL vector mismatch')
    def allocation(row, count):
        require(row.get('classification')=='SCOPED_NATIVE_PAYMENT_LEDGER_READBACK' and row.get('release_authorized') is False and row.get('result')=={'invoice_minor':'1500','outstanding_minor':'0','active_allocation_rows':count+1,'payment_count':count},'Payment Ledger readback mismatch')
    gl(results.get('invoice_native_readback',{}),'Sales Invoice','1500','0')
    gl(results.get('payment_native_readback',{}),'Payment Entry','1500')
    allocation(results.get('payment_ledger_readback',{}),1)
    require(results['invoice_native_readback']['voucher']==results.get('native_invoice')==results['payment_ledger_readback'].get('invoice') and results['payment_native_readback']['voucher']==results.get('native_payment'),'Cash voucher identity mismatch')
    tenders=report('native-evidence/native-tenders.json','SYNTHETIC',False)
    require(tenders.get('rollback_requested') is True,'Tender rollback not requested')
    gl(tenders.get('independent_invoice_gl',{}),'Sales Invoice','1500','0')
    payments=tenders.get('independent_payment_gl',[])
    require(len(payments)==3 and len({row.get('voucher') for row in payments})==3,'Distinct native payment vouchers required')
    for row in payments: gl(row,'Payment Entry','500')
    allocation(tenders.get('independent_allocations',{}),3)
    partial=tenders.get('partial',{})
    split=tenders.get('split',{})
    legs=[partial]+split.get('payments',[])
    require(len(legs)==3 and len({row.get('receipt_intent_id') for row in legs})==3 and [row.get('method') for row in legs]==['CASH','CASH','BANK_RECORDED'] and all(row.get('amount_minor')=='500' for row in legs) and [row.get('provider_status') for row in legs]==['NOT_APPLICABLE','NOT_APPLICABLE','NOT_VERIFIED'],'Tender evidence mismatch')
    require(partial.get('remaining_minor')=='1000' and split.get('remaining_minor')=='0','Tender receivable mismatch')
    shift=tenders.get('shift',{})
    require(all(identifier(row.get('receipt_intent_id')) and identifier(row.get('payment_id')) for row in legs),'Missing tender identity')
    require([row['voucher'] for row in payments]==[row['payment_id'] for row in legs],'Tender voucher identity mismatch')
    require(tenders['independent_invoice_gl']['voucher']==tenders['independent_allocations'].get('invoice')==partial.get('invoice_id')==split.get('invoice_id'),'Tender invoice identity mismatch')
    require(identifier(shift.get('shift_id')) and shift['shift_id']==partial.get('shift_id')==split.get('shift_id'),'Tender shift identity mismatch')
    require(shift.get('state')=='CLOSED' and shift.get('expected_minor')==shift.get('counted_minor')=='2000' and shift.get('difference_minor')==shift.get('ledger_difference_minor')=='0','Shift readback mismatch')
    write=report('native-evidence/durability-write.json','SYNTHETIC_NATIVE_DURABILITY_WRITE')
    require(write.get('counts')=={'Sales Invoice':1,'Payment Entry':1,'GL Entry':4,'Payment Ledger Entry':2,'Lifeline Stay':1,'Lifeline Command':4,'Lifeline Receipt Intent':1,'Lifeline Shift':1,'Lifeline Shift Payment':1,'Lifeline Alert':0},'Unexpected committed durability counts')
    restart=json.loads(read('native-evidence/database-restart.json'))
    require(restart.get('database_ready') is True and restart.get('shutdown')=='CLEAN' and type(restart.get('previous_pid')) is int and type(restart.get('restarted_pid')) is int and restart['previous_pid']!=restart['restarted_pid'],'Database restart evidence missing')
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
