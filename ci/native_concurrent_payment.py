"""Simultaneous first-write native payment qualification, disposable synthetic site only."""
import argparse,datetime as dt,json,os,pathlib,subprocess,sys,time,uuid
SITE="lifeline-v4.test"
COMPANY="LIFELINE SYNTHETIC"
ACTOR="reception@example.test"
ROOM="TEST-02"
TOTAL="1500"
WORKERS=8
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
def run_payment_transaction(db, operation, conflict, pause=time.sleep):
    for attempt in range(1,6):
        try:
            result=operation()
        except conflict:
            db.rollback()
            if attempt==5: raise
            pause(0.05*attempt)
            continue
        # Never retry a commit exception with an unknown outcome.
        db.commit()
        return result,attempt

def worker(a):
    f=connect(a)
    try:
        from lifeline_hospitality import accounting
        state=json.loads((a.work/"state.json").read_text())
        f.set_user(ACTOR)
        (a.work/f"ready-{a.worker}").touch(exist_ok=False)
        deadline=time.monotonic()+30
        while not (a.work/"go").exists():
            if time.monotonic()>deadline:raise TimeoutError("Race barrier timeout")
            time.sleep(0.01)
        stay=state["stay"]
        result,attempts=run_payment_transaction(f.db,
            lambda: accounting.receive_cash(ROOM,stay["stay_id"],stay["revision"],TOTAL,state["request_id"],state["shift_id"]),
            f.QueryDeadlockError)
        with (a.work/f"result-{a.worker}.json").open("x") as stream:
            json.dump({"result":result,"transaction_attempts":attempts},stream)
    finally:close(f)
def verify(a,state):
    f=connect(a)
    try:
        from lifeline_hospitality.native_financial_evidence import verify_voucher
        records=[json.loads((a.work/f"result-{i}.json").read_text()) for i in range(WORKERS)]
        attempts=[x["transaction_attempts"] for x in records]
        require(all(type(n) is int and 1<=n<=5 for n in attempts),"Invalid retry evidence")
        results=[x["result"] for x in records]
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
        print(json.dumps({"classification":"NATIVE_CONCURRENT_PAYMENT_WITH_BOUNDED_RECOVERY","workers":WORKERS,"identical_responses":WORKERS,"transaction_attempts":attempts,"first_attempt_successes":attempts.count(1),"recovered_after_conflict":sum(n>1 for n in attempts),"first_attempt_only":all(n==1 for n in attempts),"http_client_recovery":"NOT_RUN","new_payment_entries":1,"new_original_receipts":1,"independent_invoice":invoice,"independent_payment":payment,"release_authorized":False}))
    finally:close(f)
def main():
    p=argparse.ArgumentParser();p.add_argument("--sites-path",type=pathlib.Path,required=True);p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--worker",type=int);a=p.parse_args()
    require(os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863" and os.getuid()!=0,"Authorized restricted CI only")
    require(a.work.name=="race" and a.work.parent.name.startswith("lifeline-native."),"Disposable work directory")
    cfg=json.loads((a.sites_path/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Local synthetic site")
    if a.worker is not None:
        require(0<=a.worker<WORKERS,"Worker index");worker(a);return
    state=prepare(a)
    procs=[]
    try:
        for i in range(WORKERS):
            procs.append(subprocess.Popen([sys.executable,__file__,"--sites-path",str(a.sites_path),"--work",str(a.work),"--worker",str(i)]))
        deadline=time.monotonic()+30
        while len(list(a.work.glob("ready-*")))!=WORKERS:
            if any(x.poll() is not None for x in procs):raise RuntimeError("Worker exited before barrier")
            if time.monotonic()>deadline:raise TimeoutError("Workers not ready")
            time.sleep(0.02)
        (a.work/"go").touch(exist_ok=False)
        for process in procs:require(process.wait(timeout=90)==0,"Native worker failed")
        verify(a,state)
    finally:
        for process in procs:
            if process.poll() is None:process.terminate()
        for process in procs:
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
