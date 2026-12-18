"""Read-only independent native ledger, attachment and shift comparison."""
import argparse,hashlib,json,os,pathlib
from github_qualification_context import native_runtime
from native_durability import count,verify,require
from cross_runner_site_files import snapshot,manifest_sha

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sites-path",type=pathlib.Path,required=True)
    p.add_argument("--state",type=pathlib.Path,required=True)
    a=p.parse_args()
    require(os.getuid()!=0 and native_runtime(os.environ)=="/work/bench" and os.environ.get("LIFELINE_QUALIFICATION_MODE") in ("full-transition-prior","full-transition-target","full-transition-rollback"),"Exact restricted transition context required")
    require(a.sites_path.resolve()==pathlib.Path("/work/bench/sites") and a.state.name=="durability-state.json" and a.state.parent.name=="durable" and a.state.parent.parent.name.startswith("lifeline-native."),"Unexpected synthetic fixture paths")
    state=json.loads(a.state.read_text())
    import frappe
    frappe.init(site="lifeline-v4.test",sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        from lifeline_hospitality import api,policy,shifts
        api._gate()
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company","LIFELINE SYNTHETIC"),"Synthetic company required")
        actual=verify(frappe,state)
        require(actual==state["ledger"] and count(frappe)==state["counts"],"Native ledger or counts differ")
        cfg=frappe.conf.get("lifeline_accounting_fixture")
        shift=frappe.get_doc("Lifeline Shift",state["shift"]["shift_id"])
        payment=frappe.get_doc("Payment Entry",state["payment"]["payment_id"])
        require(shift.state=="OPEN" and shift.cash_account==cfg["cash_account"] and payment.paid_to==cfg["cash_account"] and payment.docstatus==1,"Unexpected native shift/payment")
        links=frappe.get_all("Lifeline Shift Payment",filters={"shift":shift.name},pluck="payment")
        require(links==[payment.name],"Shift payment links differ")
        minor=policy.native_minor(payment.received_amount)
        require(minor==1500 and str(shift.opening_minor)=="1000","Unexpected fixture amount")
        result=policy.reconcile_shift(shift.opening_minor,"2500",[minor],shifts._cash_balance(cfg)-int(shift.opening_native_minor))
        require(result["difference_minor"]==result["ledger_difference_minor"]=="0" and result["state"]=="CLOSED","Shift reconciliation differs")
        ledger=hashlib.sha256(json.dumps(actual,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        print(json.dumps({"classification":"SCOPED_NATIVE_TRANSITION_READBACK_NOT_RELEASE","native_ledger_sha256":ledger,"attachment_manifest_sha256":manifest_sha(snapshot(a.sites_path/"lifeline-v4.test")),"shift_difference_minor":result["difference_minor"],"native_ledger_difference_minor":result["ledger_difference_minor"],"financial_mutations":0,"release_authorized":False}))
    finally:frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
