"""Actual native master comparison on a disposable publisher site only."""
import argparse,os,pathlib,json,secrets
from github_qualification_context import validate_master_probe
from production_master_preflight import inspect_records

def main():
    validate_master_probe(os.environ)
    p=argparse.ArgumentParser();p.add_argument("--sites-path",type=pathlib.Path,required=True);args=p.parse_args()
    assert os.getuid()!=0 and args.sites_path.resolve()==pathlib.Path("/home/frappe/frappe-bench/sites")
    import frappe
    frappe.init(site="lifeline-v4.test",sites_path=str(args.sites_path));frappe.connect()
    try:
        assert frappe.local.site=="lifeline-v4.test" and frappe.conf.get("lifeline_synthetic_demo")==1
        assert frappe.conf.get("db_host")=="127.0.0.1" and int(frappe.conf.get("db_port"))==13306
        assert frappe.db.get_single_value("System Settings","time_zone")=="UTC"
        frappe.set_user("Administrator")
        f=dict(frappe.conf.lifeline_accounting_fixture)
        assert f["company"]=="LIFELINE SYNTHETIC" and frappe.db.count("Company")==1
        bank=frappe.conf.lifeline_bank_fixture
        f.update(price_list="LIFELINE SYNTHETIC USD SELLING",bank_account=bank["account"],bank_mode=bank["mode"])
        admin="master-preflight@example.test"
        assert not frappe.db.exists("User",admin)
        frappe.get_doc({"doctype":"User","email":admin,"first_name":"Disposable Master Readback","enabled":1,"user_type":"System User","send_welcome_email":0,"new_password":secrets.token_urlsafe(32),"roles":[{"role":"System Manager"}]}).insert()
        a={"administrator_identity":admin,"reception_identity":"reception@example.test","manager_identity":"manager@example.test"}
        tracked=("Company","Account","Item","Price List","Cost Center","Mode of Payment","User","Sales Invoice","Payment Entry","Lifeline Stay")
        before={kind:frappe.db.count(kind) for kind in tracked}
        observed={}
        def read(kind,name):
            doc=frappe.get_doc(kind,name);doc.check_permission("read")
            row=dict(doc.as_dict())
            # Report schema presence only, no document values or identities.
            observed.setdefault(kind,set()).update(row.keys())
            return row
        count=inspect_records(f,a,read,frappe.get_roles)
        assert count==13 and {kind:frappe.db.count(kind) for kind in tracked}==before
        assert before["Sales Invoice"]==before["Payment Entry"]==before["Lifeline Stay"]==0
        # Do not claim named administrator document access until genuinely checked.
        # The built-in Administrator here is strictly a disposable fixture operator.
        print(json.dumps({"classification":"SCOPED_ACTUAL_PUBLISHER_NATIVE_MASTER_COMPATIBILITY_NOT_RELEASE","native_records":count,"native_role_comparison":"PASS","native_master_comparison":"PASS","financial_records_created":0,"native_records_unchanged":True,"actual_named_administrator_access":"NOT_RUN","production_configuration_readback":"NOT_RUN","production_admission":False,"release_authorized":False},sort_keys=True))
    finally:frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
