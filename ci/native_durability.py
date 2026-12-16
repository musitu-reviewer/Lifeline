"""Actual synthetic financial durability qualification across separate processes.
Only the disposable GitLab fixture may be mutated. No live payments or provider calls.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import uuid

SITE="lifeline-v4.test"
COMPANY="LIFELINE SYNTHETIC"
ACTOR="reception@example.test"
ROOM="TEST-01"
TOTAL="1500"
COUNTED=("Sales Invoice","Payment Entry","GL Entry","Payment Ledger Entry","Lifeline Stay","Lifeline Command","Lifeline Receipt Intent","Lifeline Shift","Lifeline Shift Payment","Lifeline Alert")


def require(condition,message):
    if not condition: raise ValueError(message)


def count(frappe):
    return {name:frappe.db.count(name) for name in COUNTED}


def vector(debit,credit):
    return [
        {"account":debit,"account_currency":"USD","debit_minor":TOTAL,"credit_minor":"0","account_debit_minor":TOTAL,"account_credit_minor":"0"},
        {"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":TOTAL,"account_debit_minor":"0","account_credit_minor":TOTAL}
    ]


def verify(frappe,state):
    from lifeline_hospitality.native_financial_evidence import verify_voucher
    from lifeline_hospitality import policy
    cfg=frappe.conf.get("lifeline_accounting_fixture")
    require(cfg["company"]==COMPANY,"Unexpected company")
    invoice=state["invoice"]["invoice_id"];payment=state["payment"]
    evidence={
        "invoice":verify_voucher("Sales Invoice",invoice,vector(cfg["receivable_account"],cfg["income_account"]),"0"),
        "payment":verify_voucher("Payment Entry",payment["payment_id"],vector(cfg["cash_account"],cfg["receivable_account"]))
    }
    intent=frappe.get_doc("Lifeline Receipt Intent",payment["receipt_intent_id"])
    require(intent.payment==payment["payment_id"] and intent.copy_no==0,"Original receipt mismatch")
    require(frappe.db.count("Payment Entry",{"company":COMPANY})==1,"Expected one native payment")
    require(frappe.db.count("Lifeline Receipt Intent",{"payment":payment["payment_id"]})==1,"Expected one original receipt")
    require(frappe.db.count("Sales Invoice",{"company":COMPANY})==1,"Expected one native invoice")
    return evidence


def verify_split_boundary(before, after, outstanding_minor):
    """Fixed independent oracle at the boundary between two synthetic legs."""
    baseline={name:0 for name in COUNTED}
    baseline.update({"Sales Invoice":1,"GL Entry":2,"Payment Ledger Entry":1,
                     "Lifeline Stay":1,"Lifeline Command":3,"Lifeline Shift":1})
    expected={"Payment Entry":1,"GL Entry":2,"Payment Ledger Entry":1,
              "Lifeline Command":1,"Lifeline Receipt Intent":1,"Lifeline Shift Payment":1}
    require(before==baseline and set(after)==set(baseline)
            and all(type(v) is int and v>=0 for counts in (before,after) for v in counts.values()),
            "Unexpected first-leg baseline or count schema")
    require(after=={name:value+expected.get(name,0) for name,value in baseline.items()}
            and outstanding_minor=="1000","First tender effects or receivable differ")
    return expected


def abort_split_after_first_leg(frappe,path):
    """Disposable native CI process only; no live tender or application hook changes."""
    from lifeline_hospitality import api,accounting,shifts,policy
    from lifeline_hospitality.native_financial_evidence import verify_voucher,verify_receivable
    require(not path.exists() and not any(count(frappe).values()),"Fresh split interruption fixture required")
    frappe.set_user("manager@example.test")
    cfg=accounting._config()
    due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
    stay=api.check_in(ROOM,due,uuid.uuid4().hex)
    shift=shifts.open_shift("1000",uuid.uuid4().hex)
    args={"room":ROOM,"stay_id":stay["stay_id"],"revision":stay["revision"]}
    invoice=accounting.create_invoice(**args,request_id=uuid.uuid4().hex)
    require(invoice["amount_minor"]==TOTAL and invoice["currency"]=="USD","Unexpected split fixture invoice")
    before=count(frappe)
    original=accounting._post_leg
    first=[]
    def boundary(inv,config,account,mode,amount,method,reference):
        if not first:
            require(method=="CASH" and amount==500,"Expected first cash leg")
            payment,updated=original(inv,config,account,mode,amount,method,reference)
            first.append(payment.name)
            return payment,updated
        require(len(first)==1 and method=="BANK_RECORDED" and amount==1000,
                "Expected second recorded-bank leg, not yet posted")
        frappe.set_user("Administrator")
        remaining=str(policy.native_minor(frappe.get_doc("Sales Invoice",invoice["invoice_id"]).outstanding_amount))
        delta=verify_split_boundary(before,count(frappe),remaining)
        name=first[0]
        require(frappe.db.count("Lifeline Receipt Intent",{"payment":name,"copy_no":0})==1
                and frappe.db.count("Lifeline Shift Payment",{"payment":name,"shift":shift["shift_id"]})==1,
                "First leg receipt and shift link required")
        expected=[{"account":cfg["cash_account"],"account_currency":"USD","debit_minor":"500","credit_minor":"0","account_debit_minor":"500","account_credit_minor":"0"},
                  {"account":cfg["receivable_account"],"account_currency":"USD","debit_minor":"0","credit_minor":"500","account_debit_minor":"0","account_credit_minor":"500"}]
        verify_voucher("Payment Entry",name,expected)
        verify_receivable(invoice["invoice_id"],TOTAL,[{"payment_id":name,"amount_minor":"500"}],"1000")
        print(json.dumps({"classification":"SYNTHETIC_SPLIT_FIRST_LEG_BOUNDARY","observed_delta":delta,
                          "outstanding_minor":remaining,"second_leg":"NOT_POSTED","release_authorized":False}),flush=True)
        os._exit(76)
    accounting._post_leg=boundary
    try:
        accounting.receive_tenders(**args,legs=[{"method":"CASH","amount_minor":"500"},
            {"method":"BANK_RECORDED","amount_minor":"1000"}],request_id=uuid.uuid4().hex,shift_id=shift["shift_id"])
        raise ValueError("Split interruption boundary not reached")
    finally:
        accounting._post_leg=original


def record(frappe,path,lose_ack=False,abort_before_commit=False):
    from lifeline_hospitality import api, accounting, shifts
    require(not path.exists(),"State file already exists")
    require(not any(count(frappe).values()),"Fresh zero-transaction site required")
    keys={k:uuid.uuid4().hex for k in ("checkin","shift","invoice","payment")}
    due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
    frappe.set_user(ACTOR)
    stay=api.check_in(ROOM,due,keys["checkin"])
    shift=shifts.open_shift("1000",keys["shift"])
    invoice=accounting.create_invoice(ROOM,stay["stay_id"],stay["revision"],keys["invoice"])
    require(invoice["amount_minor"]==TOTAL and invoice["currency"]=="USD","Unexpected fixed fixture amount")
    payment=accounting.receive_cash(ROOM,stay["stay_id"],stay["revision"],TOTAL,keys["payment"],shift["shift_id"])
    require(payment["remaining_minor"]=="0","Unexpected remaining receivable")
    frappe.set_user("Administrator")
    state={"room":ROOM,"stay":stay,"shift":shift,"invoice":invoice,"payment":payment,"keys":keys}
    state["ledger"]=verify(frappe,state)
    state["counts"]=count(frappe)
    require(state["counts"]["Payment Entry"]==1 and state["counts"]["Sales Invoice"]==1 and state["counts"]["Lifeline Receipt Intent"]==1,"Unexpected committed fixture counts")
    if abort_before_commit:
        # The transaction contains all expected native effects, but the worker
        # exits without commit. The independent successor must observe zero
        # durable effects and must be able to acquire the same finance admission.
        require(not lose_ack,"Mutually exclusive interruption modes")
        os._exit(74)
    if lose_ack:
        # Private test oracle, not a client response. A new process must
        # independently prove commitment before accepting this oracle.
        with path.open("x") as stream:
            json.dump(state,stream,indent=2);stream.flush();os.fsync(stream.fileno())
        frappe.db.commit()
        # Deliberately lose the application response after the real commit.
        # No successful response or graceful request teardown is emitted.
        os._exit(75)
    frappe.db.commit()
    with path.open("x") as stream:
        json.dump(state,stream,indent=2);stream.flush();os.fsync(stream.fileno())
    print(json.dumps({"classification":"SYNTHETIC_NATIVE_DURABILITY_WRITE","counts":state["counts"],"release_authorized":False}))


def verify_precommit_abort(frappe,path,split=False):
    from lifeline_hospitality.finance_guard import LOCK_NAME
    require(not path.exists(),"Interrupted transaction unexpectedly wrote oracle")
    require(not any(count(frappe).values()),"Uncommitted transaction left durable effects")
    require(frappe.db.sql("SELECT IS_USED_LOCK(%s)",(LOCK_NAME,))[0][0] is None,
            "Terminated connection retained finance admission")
    print(json.dumps({"classification":"SYNTHETIC_NATIVE_SPLIT_FIRST_LEG_EXIT_ROLLBACK" if split else "SYNTHETIC_NATIVE_PRECOMMIT_EXIT_ROLLBACK",
                      "counts":count(frappe),"finance_lock_released":True,
                      "transport_fault_injection":"APPLICATION_PROCESS_EXIT_ONLY",
                      "release_authorized":False}))


def reconcile_lost_ack(frappe,path):
    from lifeline_hospitality import accounting
    state=json.loads(path.read_text())
    require(state["room"]==ROOM and state["invoice"]["amount_minor"]==TOTAL,"Independent fixture oracle mismatch")
    require(count(frappe)==state["counts"],"Lost response does not establish committed counts")
    require(verify(frappe,state)==state["ledger"],"Lost response does not establish committed ledger")
    stay=state["stay"];shift=state["shift"]
    frappe.set_user(ACTOR)
    result=accounting.receive_cash(ROOM,stay["stay_id"],stay["revision"],TOTAL,state["keys"]["payment"],shift["shift_id"])
    require(result==state["payment"],"Exact-key reconciliation differs from original native result")
    frappe.db.commit()
    frappe.set_user("Administrator")
    require(count(frappe)==state["counts"] and verify(frappe,state)==state["ledger"],"Lost-response reconciliation changed financial records")
    print(json.dumps({"classification":"SYNTHETIC_NATIVE_LOST_ACK_RECONCILIATION","counts":state["counts"],"commit_independently_observed":True,"response_lost_after_commit":True,"exact_key_replay":True,"duplicate_records":0,"transport_fault_injection":"APPLICATION_PROCESS_EXIT_ONLY","release_authorized":False}))


def replay(frappe,path):
    from lifeline_hospitality import accounting
    state=json.loads(path.read_text())
    require(state["room"]==ROOM and state["invoice"]["amount_minor"]==TOTAL,"Independent fixture oracle mismatch")
    require(count(frappe)==state["counts"],"Restart changed committed transaction counts")
    require(verify(frappe,state)==state["ledger"],"Restart changed financial readback")
    frappe.set_user(ACTOR)
    stay=state["stay"];shift=state["shift"]
    for _ in range(100):
        result=accounting.receive_cash(ROOM,stay["stay_id"],stay["revision"],TOTAL,state["keys"]["payment"],shift["shift_id"])
        require(result==state["payment"],"Original payment replay result changed")
    frappe.db.commit()
    frappe.set_user("Administrator")
    require(count(frappe)==state["counts"],"Replay created duplicate durable records")
    require(verify(frappe,state)==state["ledger"],"Replay changed financial readback")
    print(json.dumps({"classification":"SYNTHETIC_NATIVE_RESTART_REPLAY","identical_replays":100,"duplicate_records":0,"database_restart":"ORCHESTRATED_SEPARATELY","concurrent_replay":"NOT_RUN","power_loss":"NOT_RUN","release_authorized":False}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sites-path",type=Path,required=True)
    parser.add_argument("--state",type=Path,required=True)
    parser.add_argument("--phase",choices=("record","replay","record-unacknowledged","reconcile-unacknowledged","abort-before-commit","verify-precommit-abort","abort-split-after-first-leg","verify-split-abort"),required=True)
    a=parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS")=="true":
        from github_qualification_context import native_runtime
        require(a.sites_path.resolve()==Path(native_runtime(os.environ))/"sites","Exact native runtime path required")
    else:
        require(os.environ.get("CI")=="true" and os.environ.get("CI_PROJECT_ID")=="90373863","Authorized CI fixture only")
    site=(a.sites_path/SITE).resolve()
    require(site.parent==a.sites_path.resolve() and (site/"site_config.json").is_file(),"Exact site required")
    cfg=json.loads((site/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1,"Explicit synthetic opt-in required")
    require(cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Isolated local DB required")
    require(a.state.parent.name=="durable" and a.state.parent.parent.name.startswith("lifeline-native.") and a.state.name=="durability-state.json","Exact disposable state path required")
    import frappe
    frappe.init(site=SITE,sites_path=str(a.sites_path.resolve()));frappe.connect();frappe.set_user("Administrator")
    try:
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Exact synthetic company required")
        from lifeline_hospitality import api
        api._gate()
        if a.phase=="abort-split-after-first-leg":
            require(os.environ.get("GITHUB_ACTIONS")=="true","GitHub synthetic split interruption only")
            abort_split_after_first_leg(frappe,a.state)
        elif a.phase=="verify-split-abort":
            require(os.environ.get("GITHUB_ACTIONS")=="true","GitHub synthetic split reconciliation only")
            verify_precommit_abort(frappe,a.state,split=True)
        elif a.phase=="abort-before-commit":
            require(os.environ.get("GITHUB_ACTIONS")=="true","GitHub synthetic process interruption only")
            record(frappe,a.state,abort_before_commit=True)
        elif a.phase=="verify-precommit-abort":
            require(os.environ.get("GITHUB_ACTIONS")=="true","GitHub synthetic reconciliation only")
            verify_precommit_abort(frappe,a.state)
        elif a.phase=="record-unacknowledged":
            require(os.environ.get("GITHUB_ACTIONS")=="true","GitHub synthetic process interruption only")
            record(frappe,a.state,lose_ack=True)
        elif a.phase=="reconcile-unacknowledged":
            require(os.environ.get("GITHUB_ACTIONS")=="true","GitHub synthetic reconciliation only")
            reconcile_lost_ack(frappe,a.state)
        else:
            (record if a.phase=="record" else replay)(frappe,a.state)
    finally:
        frappe.db.rollback();frappe.destroy()


if __name__=="__main__": main()
