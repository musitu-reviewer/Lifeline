"""Real ERPNext synthetic statement reconciliation; no external providers."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import uuid

from github_qualification_context import native_runtime
from native_durability import SITE, COMPANY, ROOM, count, require

MANAGER="manager@example.test"
BANK="LIFELINE SYNTHETIC BANK"
ACCOUNT="LIFELINE SYNTHETIC BANK ACCOUNT"

def key():
    return uuid.uuid4().hex

def vector(debit,credit,n):
    return [{"account":debit,"account_currency":"USD","debit_minor":n,"credit_minor":"0","account_debit_minor":n,"account_credit_minor":"0"},
            {"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":n,"account_debit_minor":"0","account_credit_minor":n}]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--sites-path",type=Path,required=True)
    args=parser.parse_args()
    runtime_mode=os.environ.get("LIFELINE_RUNTIME_MODE","publisher")
    expected_workflow={"publisher":"Hospitality V4 native synthetic banking reconciliation","ubuntu-combined":"Hospitality V4 Ubuntu patched service image integration"}.get(runtime_mode)
    require(expected_workflow is not None and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_WORKFLOW")==expected_workflow,"Exact synthetic workflow required")
    if runtime_mode=="ubuntu-combined":
        require(os.environ.get("LIFELINE_QUALIFICATION_MODE")=="banking-reconciliation","Exact combined banking fixture required")
    require(os.getuid()!=0 and os.getgid()!=0 and args.sites_path.resolve()==Path(native_runtime(os.environ))/"sites","Restricted publisher runtime required")
    cfg=json.loads((args.sites_path/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg["db_host"]=="127.0.0.1" and int(cfg["db_port"])==13306,"Synthetic local database required")
    import frappe
    from lifeline_hospitality import api,accounting,shifts,policy
    from lifeline_hospitality.native_financial_evidence import verify_voucher
    from erpnext.accounts.doctype.bank_account.bank_account import get_list as bank_list
    from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import get_bank_transactions,get_linked_payments,reconcile_vouchers
    frappe.init(site=SITE,sites_path=str(args.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        api._gate()
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY) and not any(count(frappe).values()),"Fresh synthetic financial site required")
        require(not frappe.db.count("Bank Account") and not frappe.db.count("Bank Transaction"),"Fresh synthetic bank required")
        native=frappe.conf["lifeline_accounting_fixture"];bank=frappe.conf["lifeline_bank_fixture"]
        require(native["company"]==COMPANY and native["cash_account"]!=bank["account"],"Distinct bank ledger required")
        frappe.get_doc({"doctype":"Bank","bank_name":BANK}).insert()
        account=frappe.get_doc({"doctype":"Bank Account","account_name":ACCOUNT,"bank":BANK,
            "company":COMPANY,"is_company_account":1,"account":bank["account"],"is_default":1}).insert()
        frappe.db.commit()
        frappe.set_user(MANAGER)
        stay=api.check_in(ROOM,(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat(),key())
        shift=shifts.open_shift("1000",key())
        invoice=accounting.create_invoice(ROOM,stay["stay_id"],stay["revision"],key())
        require(invoice["amount_minor"]=="1500" and invoice["currency"]=="USD","Unexpected native invoice amount")
        request=key()
        legs=[{"method":"CASH","amount_minor":"500"},{"method":"BANK_RECORDED","amount_minor":"1000"}]
        result=accounting.receive_tenders(ROOM,stay["stay_id"],stay["revision"],legs,request,shift["shift_id"])
        require(result["remaining_minor"]=="0" and result["fiscal_status"]=="NOT_FISCAL","Split tender did not settle synthetic invoice")
        payments={p["method"]:p for p in result["payments"]}
        require(set(payments)=={"CASH","BANK_RECORDED"} and payments["BANK_RECORDED"]["provider_status"]=="NOT_VERIFIED","Recorded bank leg must not claim provider settlement")
        bank_id=payments["BANK_RECORDED"]["payment_id"];cash_id=payments["CASH"]["payment_id"]
        frappe.db.commit()
        posted=count(frappe)
        require(posted["Payment Entry"]==2 and posted["GL Entry"]==6 and posted["Lifeline Receipt Intent"]==2 and posted["Lifeline Shift Payment"]==2,"Unexpected split payment posting counts")
        for _ in range(10):
            require(accounting.receive_tenders(ROOM,stay["stay_id"],stay["revision"],legs,request,shift["shift_id"])==result,"Split replay changed identity")
            frappe.db.commit()
        require(count(frappe)==posted,"Split replay duplicated records")
        # The fixture manager exercises business operations; the independent
        # synthetic operator oracle is deliberately not available to that actor.
        denied_manager_oracle=False
        try:
            verify_voucher("Sales Invoice",invoice["invoice_id"],vector(native["receivable_account"],native["income_account"],"1500"),"0")
        except frappe.PermissionError:
            denied_manager_oracle=True
        require(denied_manager_oracle,"Qualification oracle must deny fixture manager")
        def ledgers():
            require(frappe.session.user==MANAGER,"Expected synthetic business actor")
            frappe.set_user("Administrator")
            try:
                return {"invoice":verify_voucher("Sales Invoice",invoice["invoice_id"],vector(native["receivable_account"],native["income_account"],"1500"),"0"),
                        "cash":verify_voucher("Payment Entry",cash_id,vector(native["cash_account"],native["receivable_account"],"500")),
                        "bank":verify_voucher("Payment Entry",bank_id,vector(bank["account"],native["receivable_account"],"1000"))}
            finally:
                frappe.set_user(MANAGER)
        before=ledgers()
        require(frappe.session.user==MANAGER,"Synthetic manager identity not restored")
        pe=frappe.get_doc("Payment Entry",bank_id)
        day=pe.posting_date
        require(not pe.clearance_date and pe.reference_no and pe.paid_to==bank["account"],"Recorded bank leg must remain uncleared before statement matching")
        require(not frappe.get_doc("Payment Entry",cash_id).clearance_date,"Cash leg unexpectedly cleared")
        txn=frappe.get_doc({"doctype":"Bank Transaction","bank_account":account.name,
            "company":COMPANY,"date":day,"currency":"USD","deposit":10,"withdrawal":0,
            "reference_number":pe.reference_no,"description":"LIFELINE SYNTHETIC STATEMENT ONLY",
            "transaction_id":"LIFELINE-SYNTHETIC-"+uuid.uuid4().hex}).insert()
        txn.submit()
        frappe.db.commit()
        require(count(frappe)==posted and ledgers()==before,"Statement ingestion changed financial postings")
        rows=bank_list(COMPANY)
        require(len(rows)==1 and rows[0]["name"]==account.name and rows[0]["account"]==bank["account"] and rows[0]["account_currency"]=="USD","Native bank account list differs")
        rows=get_bank_transactions(account.name,day,day)
        require(len(rows)==1 and rows[0]["name"]==txn.name and policy.native_minor(rows[0]["unallocated_amount"])==1000,"Native unreconciled statement differs")
        candidates=get_linked_payments(txn.name,["payment_entry"],day,day,False)
        matched=[x for x in candidates if x.get("doctype")=="Payment Entry" and x.get("name")==bank_id]
        require(len(matched)==1 and all(x.get("name")!=cash_id for x in candidates),"Native bank matching must select bank leg, not cash leg")
        vouchers=json.dumps([{"payment_doctype":"Payment Entry","payment_name":bank_id,"amount":10}])
        frappe.set_user("Guest")
        denied=False
        try:reconcile_vouchers(txn.name,vouchers)
        except frappe.PermissionError:denied=True
        finally:frappe.db.rollback()
        require(denied,"Guest bank reconciliation was not denied")
        frappe.set_user(MANAGER)
        require(count(frappe)==posted and ledgers()==before,"Denied reconciliation changed financial records")
        reconcile_vouchers(txn.name,vouchers)
        frappe.db.commit()
        def readback():
            t=frappe.get_doc("Bank Transaction",txn.name)
            require(t.status=="Reconciled" and policy.native_minor(t.allocated_amount)==1000 and policy.native_minor(t.unallocated_amount)==0,"Native statement not reconciled")
            require(len(t.payment_entries)==1 and t.payment_entries[0].payment_document=="Payment Entry" and t.payment_entries[0].payment_entry==bank_id and policy.native_minor(t.payment_entries[0].allocated_amount)==1000,"Native allocation differs")
            require(frappe.get_doc("Payment Entry",bank_id).clearance_date==day and not frappe.get_doc("Payment Entry",cash_id).clearance_date,"Cash and bank clearance isolation failed")
            require(get_bank_transactions(account.name,day,day)==[],"Reconciled item remains in unreconciled list")
            all_rows=get_bank_transactions(account.name,day,day,all_transactions=True)
            require(len(all_rows)==1 and all_rows[0]["name"]==txn.name,"Statement history differs")
            require(count(frappe)==posted and ledgers()==before,"Reconciliation changed original financial postings")
        readback()
        duplicate_rejected=False
        try:
            reconcile_vouchers(txn.name,vouchers)
        except frappe.ValidationError:
            duplicate_rejected=True
            frappe.db.rollback()
        else:
            frappe.db.commit()
        readback()
        closed=shifts.close_shift(shift["shift_id"],"1500",key())
        require(closed["expected_minor"]==closed["counted_minor"]=="1500" and closed["difference_minor"]==closed["ledger_difference_minor"]=="0" and closed["state"]=="CLOSED","Bank tender contaminated physical cash shift")
        frappe.db.commit()
        after=count(frappe)
        require(all(after[k]==v+(1 if k=="Lifeline Command" else 0) for k,v in posted.items()) and ledgers()==before,"Shift close changed financial posting authority")
        print(json.dumps({"classification":"SCOPED_NATIVE_SYNTHETIC_BANK_RECONCILIATION",
            "invoice_minor":"1500","cash_minor":"500","bank_recorded_minor":"1000",
            "provider_status":"NOT_VERIFIED","native_statement_matching":"PASS","native_reconciliation":"PASS",
            "cash_clearance_isolated":True,"guest_denied":True,"operator_oracle_manager_denied":denied_manager_oracle,"split_replays":10,"duplicate_reconciliation_rejected":duplicate_rejected,
            "duplicate_financial_records":0,"original_ledger_unchanged":True,"shift_expected_minor":"1500","shift_difference_minor":"0",
            "browser":"NOT_RUN","socket_lifecycle":"NOT_RUN","live_provider":"NOT_RUN",
            "whole_runtime":"SCOPED_EXACT_APP_IMAGE" if runtime_mode=="ubuntu-combined" else "NOT_RUN","release_authorized":False}),flush=True)
    finally:
        frappe.db.rollback()
        frappe.destroy()
if __name__=="__main__":
    main()
