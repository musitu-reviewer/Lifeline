"""Native File readback against a synthetic, local cross-runner recovery site."""
import argparse,hashlib,json,os,pathlib
SAMPLES=(("lifeline-public-fixture.txt",b"LIFELINE synthetic public attachment\n",0),
         ("lifeline-private-fixture.txt",b"LIFELINE synthetic private attachment\n",1))
def require(ok,msg):
    if not ok:raise ValueError(msg)
def main():
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("seed","verify"));p.add_argument("--sites-path",type=pathlib.Path,required=True);p.add_argument("--state",type=pathlib.Path,required=True);a=p.parse_args()
    expected_role="source" if a.phase=="seed" else "recipient"
    from github_qualification_context import native_runtime
    bench=native_runtime(os.environ)
    require(os.getuid()!=0 and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738","Exact restricted synthetic recovery required")
    if bench=="/home/frappe/frappe-bench":
        require(os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 separate runner synthetic recovery" and os.environ.get("LIFELINE_RECOVERY_ROLE")==expected_role,"Exact separate runner role required")
    else:
        from github_qualification_context import EXACT_RECOVERY_WORKFLOW,validate_exact_recovery
        mode=os.environ.get("LIFELINE_QUALIFICATION_MODE","financial")
        if os.environ.get("GITHUB_WORKFLOW")==EXACT_RECOVERY_WORKFLOW:
            require(validate_exact_recovery(os.environ)==expected_role,"Exact retained recovery role required")
        allowed=("financial","full-transition-prior") if a.phase=="seed" else ("financial","full-transition-prior","full-transition-target","full-transition-rollback")
        require(bench=="/work/bench" and (mode in allowed or (os.environ.get("GITHUB_WORKFLOW")==EXACT_RECOVERY_WORKFLOW and mode=="cross-runner-"+expected_role)),"Exact combined financial fixture required")
    require(a.sites_path.resolve()==pathlib.Path(bench)/"sites","Exact fixture required")
    require(a.state.name=="durability-state.json" and a.state.parent.name=="durable" and a.state.parent.parent.name.startswith("lifeline-native."),"Exact disposable state required")
    state=json.loads(a.state.read_text());invoice=state["invoice"]["invoice_id"]
    import frappe
    frappe.init(site="lifeline-v4.test",sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        from lifeline_hospitality import api
        api._gate()
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company","LIFELINE SYNTHETIC") and
                frappe.db.exists("Sales Invoice",invoice),"Synthetic invoice missing")
        from frappe.utils.file_manager import save_file
        rows=[]
        for filename,data,private in SAMPLES:
            if a.phase=="seed":
                doc=save_file(filename,data,"Sales Invoice",invoice,is_private=private)
            else:
                hits=frappe.get_all("File",filters={"attached_to_doctype":"Sales Invoice","attached_to_name":invoice,
                    "is_private":private},pluck="name")
                require(len(hits)==1,"Native attachment identity mismatch")
                doc=frappe.get_doc("File",hits[0])
            require(int(doc.is_private)==private and doc.attached_to_doctype=="Sales Invoice" and
                    doc.attached_to_name==invoice,"Native attachment binding mismatch")
            content=doc.get_content()
            if isinstance(content,str):content=content.encode("utf-8")
            require(content==data,"Native attachment content mismatch")
            rows.append({"private":bool(private),"bytes":len(content),"sha256":hashlib.sha256(content).hexdigest()})
        if a.phase=="seed":frappe.db.commit()
        print(json.dumps({"classification":"SCOPED_NATIVE_RECOVERY_ATTACHMENTS","phase":a.phase,
                          "attachments":rows,"native_binding":"PASS","release_authorized":False}))
    finally:
        frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
