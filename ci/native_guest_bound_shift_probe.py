"""Actual synthetic cash and mixed-tender shifts, never production admission."""
import argparse,json,os,pathlib
from github_qualification_context import validate_guest_bound_probe

def main():
    validate_guest_bound_probe(os.environ)
    parser=argparse.ArgumentParser()
    parser.add_argument("--sites-path",type=pathlib.Path,required=True)
    a=parser.parse_args()
    assert os.getuid()!=0 and a.sites_path.resolve()==pathlib.Path("/home/frappe/frappe-bench/sites")
    import frappe
    frappe.init(site="lifeline-v4.test",sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        assert frappe.local.site=="lifeline-v4.test" and frappe.conf.get("lifeline_synthetic_demo")==1
        assert frappe.conf.get("db_host")=="127.0.0.1" and int(frappe.conf.get("db_port"))==13306
        from lifeline_hospitality import qualification
        kinds=("Sales Invoice","Payment Entry","GL Entry","Payment Ledger Entry","Lifeline Stay","Lifeline Command","Lifeline Receipt Intent","Lifeline Shift","Lifeline Shift Payment")
        def counts():return {k:frappe.db.count(k) for k in kinds}
        before=counts();assert not any(before.values())
        cash=qualification.smoke("TEST-01","reception@example.test","manager@example.test")
        assert cash["results"]["native_cash_replay"]=="PASS" and cash["results"]["shift_and_receipt_intent"]=="PASS" and cash["results"]["sequential_identical_payment_requests"]==100
        assert counts()==before
        mixed=qualification.smoke_tenders("TEST-02","manager@example.test")
        assert mixed["shift"]["state"]=="CLOSED" and mixed["split"]["remaining_minor"]=="0"
        assert counts()==before
        print(json.dumps({"classification":"SCOPED_ACTUAL_PUBLISHER_GUEST_BOUND_SHIFT_NOT_RELEASE","cash_shift":"PASS","mixed_tender_shift":"PASS","cash_replays":100,"synthetic_folios":2,"actual_multi_guest":"NOT_RUN","native_transaction_rollback":"PASS","production_application_admission":False,"release_authorized":False},sort_keys=True))
    finally:frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
