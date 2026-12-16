"""Simultaneous first-write native payment qualification, disposable synthetic site only."""
import argparse,datetime as dt,json,os,pathlib,subprocess,sys,time,uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
SITE="lifeline-v4.test"
COMPANY="LIFELINE SYNTHETIC"
ACTOR="reception@example.test"
ROOM="TEST-02"
TOTAL="1500"
WORKERS=100
GROUPS=10
THREADS_PER_GROUP=10
COUNTED=("Payment Entry","Lifeline Receipt Intent","Lifeline Shift Payment","Lifeline Command","Sales Invoice")
def require(v,m):
    if not v:raise ValueError(m)
def connect(a):
    import frappe
    frappe.init(site=SITE,sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    from lifeline_hospitality import api
    api._gate()
    require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Synthetic company required")
    return frappe
def close(f):
    f.db.rollback();f.destroy()
def counts(f):
    return {k:f.db.count(k) for k in COUNTED}
def prepare(a):
    f=connect(a)
    try:
        from lifeline_hospitality import api,accounting,shifts
        require(f.db.count("Payment Entry",{"company":COMPANY})==1,"First durability case required")
        require(f.db.count("Lifeline Stay",{"room":ROOM})==0,"Fresh second room required")
        f.set_user(ACTOR)
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
        stay=api.check_in(ROOM,due,uuid.uuid4().hex)
        invoice=accounting.create_invoice(ROOM,stay["stay_id"],stay["revision"],uuid.uuid4().hex)
        require(invoice["amount_minor"]==TOTAL and invoice["currency"]=="USD","Independent fixed invoice amount")
        shift=shifts.current_shift()
        require(shift and shift["state"]=="OPEN","Open cashier shift required")
        state={"stay":stay,"invoice":invoice,"shift_id":shift["name"],"request_id":uuid.uuid4().hex}
        f.set_user("Administrator");state["before"]=counts(f)
        require(state["before"]["Sales Invoice"]==2,"Exactly two fixture invoices")
        f.db.commit()
        with (a.work/"state.json").open("x") as stream:json.dump(state,stream)
        return state
    finally:close(f)
def worker(a):
    f=connect(a)
    try:
        from lifeline_hospitality import accounting
        state=json.loads((a.work/"state.json").read_text())
        f.set_user(ACTOR)
        connection_id=int(f.db.sql("SELECT CONNECTION_ID()")[0][0])
        with (a.work/f"ready-{a.worker}").open("x") as ready:json.dump(connection_id,ready)
        deadline=time.monotonic()+120
        while not (a.work/"go").exists():
            if time.monotonic()>deadline:raise TimeoutError("Race barrier timeout")
            time.sleep(0.01)
        stay=state["stay"]
        # Retry only a database-confirmed transaction conflict, with complete rollback
        # and the identical idempotency key. Do not retry ambiguous commit outcomes.
        retries=0
        for attempt in range(8):
            try:
                result=accounting.receive_cash(ROOM,stay["stay_id"],stay["revision"],TOTAL,state["request_id"],state["shift_id"])
            except f.QueryDeadlockError:
                f.db.rollback()
                if attempt==7:raise
                retries+=1
                time.sleep(0.03*(attempt+1)+0.007*a.worker)
                continue
            f.db.commit()
            break
        (a.work/f"retries-{a.worker}.json").write_text(json.dumps(retries))
        with (a.work/f"result-{a.worker}.json").open("x") as stream:json.dump(result,stream)
    finally:close(f)
def verify(a,state):
    f=connect(a)
    try:
        from lifeline_hospitality.native_financial_evidence import verify_voucher
        results=[json.loads((a.work/f"result-{i}.json").read_text()) for i in range(WORKERS)]
        require(all(x==results[0] for x in results),"Concurrent responses not identical")
        result=results[0]
        require(result["invoice_id"]==state["invoice"]["invoice_id"] and result["remaining_minor"]=="0","Wrong native payment response")
        after=counts(f)
        expected_delta={"Payment Entry":1,"Lifeline Receipt Intent":1,"Lifeline Shift Payment":1,"Lifeline Command":1,"Sales Invoice":0}
        require({k:after[k]-state["before"][k] for k in COUNTED}==expected_delta,"Duplicate or missing native transaction record")
        cfg=f.conf.get("lifeline_accounting_fixture")
        def vector(debit,credit):
            return [{"account":debit,"account_currency":"USD","debit_minor":TOTAL,"credit_minor":"0","account_debit_minor":TOTAL,"account_credit_minor":"0"},{"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":TOTAL,"account_debit_minor":"0","account_credit_minor":TOTAL}]
        invoice=verify_voucher("Sales Invoice",result["invoice_id"],vector(cfg["receivable_account"],cfg["income_account"]),"0")
        payment=verify_voucher("Payment Entry",result["payment_id"],vector(cfg["cash_account"],cfg["receivable_account"]))
        require(f.db.count("Lifeline Receipt Intent",{"payment":result["payment_id"],"copy_no":0})==1,"Original receipt not unique")
        print(json.dumps({"classification":"NATIVE_CONCURRENT_FIRST_PAYMENT","workers":WORKERS,"unique_ready_database_connections":len({json.loads((a.work/f"ready-{i}").read_text()) for i in range(WORKERS)}),"process_groups":GROUPS,"threads_per_group":THREADS_PER_GROUP,"transaction_conflict_retries":sum(json.loads((a.work/f"retries-{i}.json").read_text()) for i in range(WORKERS)),"retry_boundary":"SYNTHETIC_CALLER_ONLY","identical_responses":WORKERS,"new_payment_entries":1,"new_original_receipts":1,"independent_invoice":invoice,"independent_payment":payment,"release_authorized":False}))
    finally:close(f)
def main():
    p=argparse.ArgumentParser();p.add_argument("--sites-path",type=pathlib.Path,required=True);p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--group",type=int);a=p.parse_args()
    require(os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863" and os.getuid()!=0,"Authorized restricted CI only")
    require(a.work.name=="race" and a.work.parent.name.startswith("lifeline-native."),"Disposable work directory")
    cfg=json.loads((a.sites_path/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Local synthetic site")
    if a.group is not None:
        require(0<=a.group<GROUPS,"Group index")
        # All 100 clients have independent native connections before the same barrier.
        with ThreadPoolExecutor(max_workers=THREADS_PER_GROUP) as pool:
            futures=[pool.submit(worker,SimpleNamespace(sites_path=a.sites_path,work=a.work,worker=a.group*THREADS_PER_GROUP+i)) for i in range(THREADS_PER_GROUP)]
            for future in futures:future.result(timeout=180)
        return
    state=prepare(a)
    procs=[]
    try:
        for i in range(GROUPS):
            procs.append(subprocess.Popen([sys.executable,__file__,"--sites-path",str(a.sites_path),"--work",str(a.work),"--group",str(i)]))
        deadline=time.monotonic()+30
        while len(list(a.work.glob("ready-*")))!=WORKERS:
            if any(x.poll() is not None for x in procs):raise RuntimeError("Worker exited before barrier")
            if time.monotonic()>deadline:raise TimeoutError("Workers not ready")
            time.sleep(0.02)
        # Readiness files are created just before the common start signal; wait
        # briefly for all JSON writes, not for any transaction completion.
        deadline=time.monotonic()+10
        while True:
            try:ids=[json.loads((a.work/f"ready-{i}").read_text()) for i in range(WORKERS)]
            except (OSError,ValueError):
                if time.monotonic()>deadline:raise TimeoutError("Connection identity barrier incomplete")
                time.sleep(.02);continue
            break
        require(len(set(ids))==WORKERS,"100 distinct ready database connections required")
        (a.work/"go").touch(exist_ok=False)
        for process in procs:require(process.wait(timeout=180)==0,"Native worker failed")
        verify(a,state)
    finally:
        for process in procs:
            if process.poll() is None:process.terminate()
        for process in procs:
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
