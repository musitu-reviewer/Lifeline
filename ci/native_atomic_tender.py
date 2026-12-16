"""Actual native tender transaction interruption, isolated synthetic CI only."""
import argparse,datetime as dt,json,os,pathlib,uuid
SITE="lifeline-v4.test"; COMPANY="LIFELINE SYNTHETIC"; ROOM="TEST-01"; ACTOR="manager@example.test"
TOTAL="1500"; LEGS=[{"method":"CASH","amount_minor":"500"},{"method":"BANK_RECORDED","amount_minor":"1000"}]
COUNTED=("Sales Invoice","Payment Entry","GL Entry","Payment Ledger Entry","Lifeline Stay","Lifeline Command","Lifeline Receipt Intent","Lifeline Shift","Lifeline Shift Payment","Lifeline Alert")
def require(ok,m):
    if not ok:raise ValueError(m)
def write(p,data):
    with p.open("x") as f:json.dump(data,f,indent=2);f.flush();os.fsync(f.fileno())
def counts(f):return {n:f.db.count(n) for n in COUNTED}
def vector(debit,credit,n):
    return [{"account":debit,"account_currency":"USD","debit_minor":n,"credit_minor":"0","account_debit_minor":n,"account_credit_minor":"0"},{"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":n,"account_debit_minor":"0","account_credit_minor":n}]
def check_invoice(f,state,outstanding):
    from lifeline_hospitality.native_financial_evidence import verify_voucher
    cfg=f.conf.get("lifeline_accounting_fixture")
    return verify_voucher("Sales Invoice",state["invoice"]["invoice_id"],vector(cfg["receivable_account"],cfg["income_account"],TOTAL),outstanding)
def prepare(f,a):
    from lifeline_hospitality import api,accounting,shifts
    require(not any(counts(f).values()),"Fresh transaction-free site required")
    f.set_user(ACTOR)
    due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
    stay=api.check_in(ROOM,due,uuid.uuid4().hex)
    shift=shifts.open_shift("1000",uuid.uuid4().hex)
    invoice=accounting.create_invoice(ROOM,stay["stay_id"],stay["revision"],uuid.uuid4().hex)
    require(invoice["amount_minor"]==TOTAL and invoice["currency"]=="USD","Fixed fixture oracle")
    state={"invoice":invoice,"stay":stay,"shift":shift,"request":uuid.uuid4().hex}
    f.set_user("Administrator");state["before"]=counts(f);state["invoice_gl"]=check_invoice(f,state,TOTAL)
    require(state["before"]["Payment Entry"]==0 and state["before"]["GL Entry"]==2,"Initial native ledger state")
    f.db.commit();write(a.work/"state.json",state)
    print(json.dumps({"classification":"SYNTHETIC_ATOMIC_TENDER_PREPARED","counts":state["before"],"release_authorized":False}))
def pay(accounting,state):
    stay=state["stay"]
    return accounting.receive_tenders(ROOM,stay["stay_id"],stay["revision"],LEGS,state["request"],state["shift"]["shift_id"])
def interrupted(f,a,state):
    from lifeline_hospitality import accounting,policy
    f.set_user(ACTOR);original=accounting._post_leg;calls=0
    def instrumented(inv,cfg,account,mode,amount,method,reference):
        nonlocal calls
        calls+=1
        if calls==2:
            # First leg and original receipt/shift links have executed inside
            # the open native transaction. Exit before the second leg.
            now=counts(f);before=state["before"]
            require(policy.native_minor(inv.outstanding_amount)==1000,"First leg outstanding oracle")
            for name,delta in {"Payment Entry":1,"GL Entry":2,"Lifeline Receipt Intent":1,"Lifeline Shift Payment":1,"Lifeline Command":0}.items():
                require(now[name]-before[name]==delta,"Unexpected pre-interruption transaction state "+name)
            write(a.work/"interrupted.json",{"classification":"SYNTHETIC_INTERRUPTION_AFTER_FIRST_NATIVE_LEG","first_leg_posted_in_open_transaction":True,"remaining_minor":"1000","counts":now,"release_authorized":False})
            os._exit(73)
        return original(inv,cfg,account,mode,amount,method,reference)
    accounting._post_leg=instrumented
    try:pay(accounting,state)
    finally:accounting._post_leg=original
    raise ValueError("Expected interruption did not occur")
def verify(f,a,state):
    require((a.work/"interrupted.json").is_file(),"Controlled exit evidence required")
    require(counts(f)==state["before"],"Partial transaction survived connection termination")
    require(check_invoice(f,state,TOTAL)==state["invoice_gl"],"Original invoice changed")
    print(json.dumps({"classification":"NATIVE_ATOMIC_TENDER_ROLLBACK_READBACK","partial_payment_records":0,"partial_receipt_records":0,"invoice_outstanding_minor":TOTAL,"unchanged_counts":True,"release_authorized":False}))
def retry(f,a,state):
    from lifeline_hospitality import accounting
    require(counts(f)==state["before"],"Retry requires independently clean rollback")
    f.set_user(ACTOR)
    result=pay(accounting,state)
    require(result["remaining_minor"]=="0" and len(result["payments"])==2,"Exact two-leg retry required")
    for _ in range(99):require(pay(accounting,state)==result,"Same-key tender replay changed")
    f.db.commit();write(a.work/"result.json",result)
    print(json.dumps({"classification":"NATIVE_ATOMIC_TENDER_SAME_KEY_RETRY","identical_requests":100,"release_authorized":False}))
def final(f,a,state):
    from lifeline_hospitality.native_financial_evidence import verify_voucher,verify_receivable
    result=json.loads((a.work/"result.json").read_text())
    after=counts(f);expected={"Sales Invoice":0,"Payment Entry":2,"GL Entry":4,"Payment Ledger Entry":2,"Lifeline Stay":0,"Lifeline Command":1,"Lifeline Receipt Intent":2,"Lifeline Shift":0,"Lifeline Shift Payment":2,"Lifeline Alert":0}
    require({k:after[k]-state["before"][k] for k in COUNTED}==expected,"Unexpected final durable record counts")
    cfg=f.conf.get("lifeline_accounting_fixture");bank=f.conf.get("lifeline_bank_fixture")
    payments=result["payments"];require([p["amount_minor"] for p in payments]==["500","1000"],"Independent tender amount oracle")
    invoice=check_invoice(f,state,"0")
    gl=[verify_voucher("Payment Entry",p["payment_id"],vector(account,cfg["receivable_account"],n)) for p,account,n in zip(payments,[cfg["cash_account"],bank["account"]],["500","1000"],strict=True)]
    allocations=verify_receivable(state["invoice"]["invoice_id"],TOTAL,[{"payment_id":p["payment_id"],"amount_minor":n} for p,n in zip(payments,["500","1000"],strict=True)],"0")
    print(json.dumps({"classification":"NATIVE_ATOMIC_TENDER_FINAL_READBACK","native_invoice":invoice,"native_payments":gl,"native_allocations":allocations,"duplicates":0,"release_authorized":False}))
def main():
    p=argparse.ArgumentParser();p.add_argument("--sites-path",type=pathlib.Path,required=True);p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--phase",choices=("prepare","interrupt","verify","retry","final"),required=True);a=p.parse_args()
    require(os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863" and os.getuid()!=0,"Restricted CI only")
    require(a.work.name=="atomic" and a.work.parent.name.startswith("lifeline-native."),"Exact disposable work path")
    cfg=json.loads((a.sites_path/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Local synthetic site only")
    import frappe
    frappe.init(site=SITE,sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        from lifeline_hospitality import api
        api._gate();require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Exact synthetic company")
        if a.phase=="prepare":prepare(frappe,a)
        else:
            state=json.loads((a.work/"state.json").read_text())
            {"interrupt":interrupted,"verify":verify,"retry":retry,"final":final}[a.phase](frappe,a,state)
    finally:frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
