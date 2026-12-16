"""Bounded concurrent synthetic payment qualification; never a production workload."""
import argparse
import datetime as dt
import json
import multiprocessing as mp
import os
from pathlib import Path
import time
import traceback
from collections import Counter
import uuid
from concurrent.futures import ThreadPoolExecutor

SITE='lifeline-v4.test'
COMPANY='LIFELINE SYNTHETIC'
ACTOR='reception@example.test'
ROOM='TEST-02'
TOTAL='1500'
DISTINCT_COMMANDS=10
PARTIAL='150'
WORKERS=100
GROUPS=10
THREADS_PER_GROUP=10
COUNTED=('Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry','Lifeline Stay','Lifeline Command','Lifeline Receipt Intent','Lifeline Shift','Lifeline Shift Payment','Lifeline Alert')
DELTA={'Payment Entry':1,'GL Entry':2,'Payment Ledger Entry':1,'Lifeline Command':1,'Lifeline Receipt Intent':1,'Lifeline Shift Payment':1}


def require(ok,message):
    if not ok: raise ValueError(message)


def validate_wave(reports, workers, attempts, allow_initial_errors, expected=None):
    require(len(reports)==workers and sorted(r['worker'] for r in reports)==list(range(workers)), 'Incomplete or duplicate worker reports')
    results=[]
    for report in reports:
        require(not report.get('setup_failed') and len(report['results'])+len(report['errors'])==attempts,'Worker did not finish its attempts')
        require(allow_initial_errors or not report['errors'],'Committed replay failed')
        require(all(error == 'QueryDeadlockError' for error in report['errors']), 'Unexpected first-use error')
        results.extend(report['results'])
    require(bool(results),'No acknowledged payment')
    reference=expected if expected is not None else results[0]
    require(isinstance(reference,dict) and all(isinstance(reference.get(k),str) and reference[k] for k in ('payment_id','receipt_intent_id','invoice_id')) and reference.get('remaining_minor')=='0','Incomplete acknowledged payment')
    require(all(r==reference for r in results),'Acknowledged outcomes disagree')
    return reference


def validate_distinct_wave(reports, workers, commands, expected=None):
    require(workers%commands==0 and commands==DISTINCT_COMMANDS,'Unexpected distinct command grouping')
    require(len(reports)==workers and sorted(r['worker'] for r in reports)==list(range(workers)),'Incomplete worker set')
    groups={}
    for report in reports:
        require(not report.get('setup_failed') and report['errors']==[] and len(report['results'])==1,'Distinct payment acknowledgement failed')
        result=report['results'][0]
        require(isinstance(result,dict) and all(isinstance(result.get(k),str) and result[k] for k in ('payment_id','receipt_intent_id','invoice_id','shift_id')) and result.get('amount_minor')==PARTIAL and result.get('currency')=='USD','Incomplete distinct payment result')
        group=report['worker']%commands
        require(group not in groups or groups[group]==result,'Same-key distinct wave results disagree')
        groups[group]=result
    require(len(groups)==commands and len({v['payment_id'] for v in groups.values()})==commands and len({v['receipt_intent_id'] for v in groups.values()})==commands,'Different keys did not create distinct payment and receipt identities')
    require(len({v['invoice_id'] for v in groups.values()})==len({v['shift_id'] for v in groups.values()})==1,'Distinct commands must settle one invoice and shift')
    require({v['remaining_minor'] for v in groups.values()}=={str(i*int(PARTIAL)) for i in range(commands)},'Intermediate receivable history mismatch')
    if expected is not None:require(groups==expected,'Distinct command replay changed outcomes')
    return groups


def verify_connections(reports, workers):
    ids = [r.get('connection_id') for r in reports]
    require(len(ids) == workers and all(type(v) is int and v > 0 for v in ids) and len(set(ids)) == workers, 'Distinct simultaneous native database connections required')
    return len(ids)


def verify_delta(before, after):
    require(set(before)==set(after)==set(COUNTED),'Incomplete transaction counts')
    require(all(type(before[k]) is int and type(after[k]) is int and before[k]>=0 and after[k]==before[k]+DELTA.get(k,0) for k in COUNTED),'Unexpected committed transaction delta')
    return dict(DELTA)


def count(frappe):
    return {k:frappe.db.count(k) for k in COUNTED}


def connect(sites):
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        from github_qualification_context import native_runtime
        expected_sites=Path(native_runtime(os.environ))/'sites'
    else:
        require(os.environ.get('CI')=='true' and os.environ.get('CI_PROJECT_ID')=='90373863','Authorized disposable CI required')
        expected_sites=Path('/home/frappe/frappe-bench/sites')
    require(os.getuid() != 0, 'Restricted application identity required')
    sites=Path(sites).resolve(); site=(sites/SITE).resolve()
    require(sites==expected_sites and site.parent==sites,'Exact disposable site required')
    config=site/'site_config.json'
    require(config.is_file() and not config.is_symlink(),'Missing synthetic site configuration')
    cfg=json.loads(config.read_text())
    require(type(cfg.get('lifeline_synthetic_demo')) is int and cfg['lifeline_synthetic_demo']==1 and cfg.get('db_host')=='127.0.0.1' and int(cfg.get('db_port',0))==13306,'Isolated synthetic database required')
    import frappe
    frappe.init(site=SITE,sites_path=str(sites));frappe.connect();frappe.set_user('Administrator')
    try:
        from lifeline_hospitality import api
        api._gate()
        require(frappe.db.count('Company')==1 and frappe.db.exists('Company',COMPANY),'Exact synthetic company required')
    except BaseException:
        frappe.db.rollback();frappe.destroy();raise
    return frappe


def error_location(exc):
    # Only code identifiers and line numbers; no exception message, locals,
    # SQL arguments, credentials, or full filesystem paths in evidence.
    frames = traceback.extract_tb(exc.__traceback__)
    selected = [f for f in frames if Path(f.filename).name in {
        'native_concurrency.py', 'accounting.py', 'api.py', 'shifts.py',
        'document.py', 'database.py', 'receipts.py', 'payment_entry.py', 'command_claim.py',
        'command_claim.py', 'finance_guard.py'}]
    return [{'file':Path(f.filename).name,'function':f.name,'line':f.lineno}
            for f in selected[-12:]]


def native_error_code(exc):
    # Frappe maps both MariaDB LOCK_DEADLOCK and CHECKREAD to the same class.
    # Capture only numeric driver errno, never the query or error message.
    cause=exc.__cause__
    if cause is not None and cause.args and type(cause.args[0]) is int:
        return cause.args[0]
    return None


def worker(index,sites,args,attempts,barrier,queue):
    report={'worker':index,'results':[],'errors':[],'error_locations':[],'native_error_codes':[]}; frappe=None
    try:
        frappe=connect(sites)
        from lifeline_hospitality import accounting
        frappe.set_user(ACTOR)
        report['connection_id'] = int(frappe.db.sql('SELECT CONNECTION_ID()')[0][0])
        frappe.db.rollback()
        barrier.wait(timeout=120)
        for _ in range(attempts):
            try:
                result=accounting.receive_cash(**(args[index] if isinstance(args,list) else args))
            except Exception as exc:
                frappe.db.rollback()
                # An error before commit can be classified only after rollback.
                report['errors'].append(type(exc).__name__)
                report['native_error_codes'].append(native_error_code(exc))
                report['error_locations'].append(error_location(exc))
                continue
            # A commit exception is an uncertain outcome, not a known rollback.
            # Do not retry it or classify it as a transaction conflict here.
            frappe.db.commit()
            from lifeline_hospitality.finance_guard import LOCK_NAME
            holder=frappe.db.sql('SELECT IS_USED_LOCK(%s)',(LOCK_NAME,))[0][0]
            require(holder!=report['connection_id'],'Committed connection retained finance lock')
            report['results'].append(result)
    except Exception as exc:
        report['setup_failed']=type(exc).__name__
        report['error_locations'].append(error_location(exc))
    finally:
        if frappe is not None:
            frappe.db.rollback();frappe.destroy()
        queue.put(report)


def worker_group(group, sites, args, attempts, barrier, queue):
    with ThreadPoolExecutor(max_workers=THREADS_PER_GROUP) as pool:
        futures = [pool.submit(worker, group * THREADS_PER_GROUP + i, sites, args, attempts, barrier, queue) for i in range(THREADS_PER_GROUP)]
        for future in futures:
            future.result(timeout=240)


def run_wave(sites,args,attempts):
    require(not isinstance(args,list) or len(args)==WORKERS,'Exact worker argument set required')
    ctx=mp.get_context('spawn')
    barrier=ctx.Barrier(WORKERS); queue=ctx.Queue()
    processes=[ctx.Process(target=worker_group,args=(i,sites,args,attempts,barrier,queue)) for i in range(GROUPS)]
    deadline=time.monotonic()+300
    try:
        for p in processes: p.start()
        reports=[queue.get(timeout=max(1,deadline-time.monotonic())) for _ in range(WORKERS)]
        for p in processes:
            p.join(timeout=max(0,deadline-time.monotonic()))
        require(all(p.exitcode==0 for p in processes),'Worker exit not successful')
        verify_connections(reports, WORKERS)
        return reports
    finally:
        for p in processes:
            if p.pid is not None and p.is_alive(): p.terminate();p.join(timeout=5)
        queue.close();queue.join_thread()


def verify_native(frappe, result, invoice, shift):
    from lifeline_hospitality.native_financial_evidence import verify_voucher, verify_receivable
    cfg=frappe.conf.get('lifeline_accounting_fixture')
    require(cfg['company']==COMPANY and result['invoice_id']==invoice and result['shift_id']==shift and result['amount_minor']==TOTAL and result['currency']=='USD','Unexpected payment identity or amount')
    def vector(debit,credit):
        return [{'account':debit,'account_currency':'USD','debit_minor':TOTAL,'credit_minor':'0','account_debit_minor':TOTAL,'account_credit_minor':'0'},
                {'account':credit,'account_currency':'USD','debit_minor':'0','credit_minor':TOTAL,'account_debit_minor':'0','account_credit_minor':TOTAL}]
    receipt=frappe.get_doc('Lifeline Receipt Intent',result['receipt_intent_id'])
    require(receipt.payment==result['payment_id'] and receipt.copy_no==0 and receipt.state=='PENDING','Original receipt mismatch')
    require(frappe.db.count('Lifeline Receipt Intent',{'payment':result['payment_id']})==1 and frappe.db.count('Lifeline Shift Payment',{'payment':result['payment_id'],'shift':shift})==1,'Receipt or shift linkage mismatch')
    return {'invoice':verify_voucher('Sales Invoice',invoice,vector(cfg['receivable_account'],cfg['income_account']),'0'),
            'payment':verify_voucher('Payment Entry',result['payment_id'],vector(cfg['cash_account'],cfg['receivable_account'])),
            'allocations':verify_receivable(invoice,TOTAL,[{'payment_id':result['payment_id'],'amount_minor':TOTAL}],'0')}


def distinct_payment_wave(sites,shift):
    # Additional synthetic invoice, ten distinct partial commands, each
    # delivered simultaneously by ten independent database connections.
    room='TEST-03'
    frappe=connect(sites)
    try:
        from lifeline_hospitality import api, accounting
        require(not frappe.db.exists('Lifeline Room',room),'Fresh distinct-payment room required')
        frappe.get_doc({'doctype':'Lifeline Room','code':room,'room_label':room,'capacity':2,'readiness':'READY'}).insert()
        frappe.db.commit()
        frappe.set_user(ACTOR)
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
        stay=api.check_in(room,due,uuid.uuid4().hex)
        invoice=accounting.create_invoice(room,stay['stay_id'],stay['revision'],uuid.uuid4().hex)
        require(invoice['amount_minor']==TOTAL and invoice['currency']=='USD','Unexpected distinct-payment invoice')
        keys=[uuid.uuid4().hex for _ in range(DISTINCT_COMMANDS)]
        requests=[dict(room=room,stay_id=stay['stay_id'],revision=stay['revision'],amount_minor=PARTIAL,request_id=keys[i%DISTINCT_COMMANDS],shift_id=shift) for i in range(WORKERS)]
        frappe.db.commit();frappe.set_user('Administrator')
        before=count(frappe)
    finally:
        frappe.db.rollback();frappe.destroy()
    first=run_wave(str(sites),requests,1)
    print(json.dumps({'classification':'NATIVE_DISTINCT_FIRST_WAVE','workers':WORKERS,'acknowledged':sum(len(r['results']) for r in first),'errors':dict(Counter(e for r in first for e in r['errors'])),'release_authorized':False}),flush=True)
    groups=validate_distinct_wave(first,WORKERS,DISTINCT_COMMANDS)
    def readback(frappe):
        from lifeline_hospitality.native_financial_evidence import verify_voucher,verify_receivable
        cfg=frappe.conf.get('lifeline_accounting_fixture')
        def postings(debit,credit,amount):
            return [{'account':debit,'account_currency':'USD','debit_minor':amount,'credit_minor':'0','account_debit_minor':amount,'account_credit_minor':'0'},
                    {'account':credit,'account_currency':'USD','debit_minor':'0','credit_minor':amount,'account_debit_minor':'0','account_credit_minor':amount}]
        after=count(frappe)
        delta={k:v*DISTINCT_COMMANDS for k,v in DELTA.items()}
        require(all(after[k]==before[k]+delta.get(k,0) for k in COUNTED),'Distinct native committed count mismatch')
        invoice_check=verify_voucher('Sales Invoice',invoice['invoice_id'],postings(cfg['receivable_account'],cfg['income_account'],TOTAL),'0')
        payments=[]
        for result in groups.values():
            require(result['invoice_id']==invoice['invoice_id'] and result['shift_id']==shift,'Distinct payment invoice or shift mismatch')
            pid=result['payment_id']
            intent=frappe.get_doc('Lifeline Receipt Intent',result['receipt_intent_id'])
            require(intent.payment==pid and intent.copy_no==0 and intent.state=='PENDING','Distinct original receipt mismatch')
            require(frappe.db.count('Lifeline Receipt Intent',{'payment':pid})==1 and frappe.db.count('Lifeline Shift Payment',{'payment':pid,'shift':shift})==1,'Duplicate receipt or shift linkage')
            verify_voucher('Payment Entry',pid,postings(cfg['cash_account'],cfg['receivable_account'],PARTIAL))
            payments.append({'payment_id':pid,'amount_minor':PARTIAL})
        allocation=verify_receivable(invoice['invoice_id'],TOTAL,payments,'0')
        return {'counts':after,'delta':delta,'invoice':invoice_check,'allocation':allocation}
    frappe=connect(sites)
    try:
        baseline=readback(frappe)
    finally:
        frappe.db.rollback();frappe.destroy()
    repeated=run_wave(str(sites),requests,1)
    validate_distinct_wave(repeated,WORKERS,DISTINCT_COMMANDS,groups)
    frappe=connect(sites)
    try:
        require(readback(frappe)==baseline,'Distinct command replay changed committed evidence')
        from lifeline_hospitality import shifts
        frappe.set_user(ACTOR)
        # Initial float 1000 plus three fully settled 1500-cent invoices.
        closed=shifts.close_shift(shift,'5500',uuid.uuid4().hex)
        require(closed['state']=='CLOSED' and closed['expected_minor']==closed['counted_minor']=='5500' and closed['difference_minor']==closed['ledger_difference_minor']=='0','Distinct payment shift reconciliation failed')
        frappe.db.commit()
    finally:
        frappe.db.rollback();frappe.destroy()
    frappe=connect(sites)
    try:
        require(frappe.get_doc('Lifeline Shift',shift).state=='CLOSED','Committed shift close missing')
        final=count(frappe)
        require(all(final[k]==baseline['counts'][k]+(1 if k=='Lifeline Command' else 0) for k in COUNTED),'Shift close changed financial counts')
    finally:
        frappe.db.rollback();frappe.destroy()
    print(json.dumps({'classification':'SCOPED_NATIVE_DISTINCT_PARTIAL_PAYMENT_WAVE','first_attempts':WORKERS,'distinct_commands':DISTINCT_COMMANDS,'copies_per_command':WORKERS//DISTINCT_COMMANDS,'acknowledged':WORKERS,'distinct_connections':verify_connections(first,WORKERS),'parallel_replays':WORKERS,'replay_connections':verify_connections(repeated,WORKERS),'committed_delta':baseline['delta'],'outstanding_minor':'0','shift_expected_minor':'5500','shift_difference_minor':'0','duplicate_records':0,'release_authorized':False}),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sites-path',type=Path,required=True)
    parser.add_argument('--state',type=Path,required=True)
    a=parser.parse_args(); state=a.state
    require(state.name=='durability-state.json' and state.parent.name=='durable' and state.parent.parent.name.startswith('lifeline-native.') and state.is_file() and not state.is_symlink(),'Exact disposable previous checkpoint required')
    previous=json.loads(state.read_text())
    frappe=connect(a.sites_path)
    try:
        from lifeline_hospitality import api, accounting
        require(count(frappe)==previous['counts'] and previous['room']=='TEST-01','Previous durability checkpoint changed')
        frappe.set_user(ACTOR)
        shift=previous['shift']['shift_id']
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
        stay=api.check_in(ROOM,due,uuid.uuid4().hex)
        invoice=accounting.create_invoice(ROOM,stay['stay_id'],stay['revision'],uuid.uuid4().hex)
        require(invoice['amount_minor']==TOTAL and invoice['currency']=='USD','Independent fixture amount mismatch')
        args=dict(room=ROOM,stay_id=stay['stay_id'],revision=stay['revision'],amount_minor=TOTAL,request_id=uuid.uuid4().hex,shift_id=shift)
        frappe.db.commit();frappe.set_user('Administrator')
        before=count(frappe);frappe.db.rollback()
    finally:
        frappe.db.rollback();frappe.destroy()
    # All first-use requests must acknowledge the same result without errors.
    # A successful replay must not mask a first-use transaction failure.
    first=run_wave(str(a.sites_path),args,1)
    print(json.dumps({'classification':'NATIVE_FIRST_USE_WAVE','workers':WORKERS,'acknowledged':sum(len(r['results']) for r in first),'errors':[e for r in first for e in r['errors']],'release_authorized':False}),flush=True)
    locations=Counter(json.dumps(loc,sort_keys=True) for r in first for loc in r['error_locations'])
    print(json.dumps({'classification':'NATIVE_FIRST_USE_FAILURE_LOCATIONS',
                      'locations':[{'frames':json.loads(k),'count':v} for k,v in locations.most_common(10)],
                      'driver_errno_counts':dict(Counter(str(code) for r in first for code in r.get('native_error_codes',[]))),
                      'release_authorized':False}),flush=True)
    # Read back any acknowledged transaction before enforcing the stricter
    # responsiveness gate. This is diagnostic evidence, never an acceptance waiver.
    result=validate_wave(first,WORKERS,1,True)
    frappe=connect(a.sites_path)
    try:
        after=count(frappe);delta=verify_delta(before,after)
        evidence=verify_native(frappe,result,invoice['invoice_id'],shift)
    finally:
        frappe.db.rollback();frappe.destroy()
    print(json.dumps({'classification':'NATIVE_FIRST_USE_INDEPENDENT_READBACK',
                      'committed_delta':delta,'native_readback':evidence,
                      'release_authorized':False}),flush=True)
    validate_wave(first,WORKERS,1,False)
    repeated=run_wave(str(a.sites_path),args,1)
    validate_wave(repeated,WORKERS,1,False,result)
    frappe=connect(a.sites_path)
    try:
        require(count(frappe)==after and verify_native(frappe,result,invoice['invoice_id'],shift)==evidence,'Replay changed durable financial evidence')
    finally:
        frappe.db.rollback();frappe.destroy()
    print(json.dumps({'classification':'SCOPED_NATIVE_CONCURRENT_PAYMENT','workers':WORKERS,'process_groups':GROUPS,'threads_per_group':THREADS_PER_GROUP,'first_attempts':WORKERS,'first_distinct_connections':verify_connections(first,WORKERS),'first_acknowledged':sum(len(r['results']) for r in first),'first_errors':[e for r in first for e in r['errors']],'parallel_replay_requests':WORKERS,'replay_distinct_connections':verify_connections(repeated,WORKERS),'committed_delta':delta,'native_readback':evidence,'duplicate_records':0,'release_authorized':False}))

    if os.environ.get('GITHUB_ACTIONS')=='true':distinct_payment_wave(a.sites_path,shift)


if __name__=='__main__':main()
