"""Actual native synthetic invoice, payment and receipt renderer parity."""
import argparse,hashlib,json,os,pathlib,sys
SITE="lifeline-v4.test"
COMPANY="LIFELINE SYNTHETIC"
WORKFLOW="Hospitality V4 native financial PDF reference"
LABELS=frozenset(("invoice","payment","receipt"))
def require(v,m):
    if not v:raise ValueError(m)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def guard(a):
    from github_qualification_context import validate
    validate(os.environ,"native_erpnext_baseline")
    require(os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_WORKFLOW")==WORKFLOW,"Dedicated synthetic PDF workflow only")
    require(os.getuid()!=0,"Non-root native PDF process required")
    require(a.bench.resolve()==pathlib.Path("/home/frappe/frappe-bench") and a.work.name=="pdf" and a.work.parent.name.startswith("lifeline-native."),"Disposable fixture only")
    require(a.state.resolve()==(a.work.parent/"durable/durability-state.json").resolve(),"Exact durable fixture state required")
    require(a.work.resolve().parent==a.work.parent.resolve() and not a.work.is_symlink(),"Exact disposable PDF directory required")
    cfg=json.loads((a.bench/"sites"/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Local synthetic site required")
def extract(a):
    import frappe
    from frappe.utils.pdf import prepare_options
    frappe.init(site=SITE,sites_path=str(a.bench/"sites"));frappe.connect();frappe.set_user("Administrator")
    try:
        from lifeline_hospitality import api
        api._gate()
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Synthetic company only")
        from native_durability import count,verify
        state=json.loads(a.state.read_text())
        require(state["invoice"]["amount_minor"]=="1500" and state["invoice"]["currency"]=="USD","Independent fixture amount mismatch")
        require(count(frappe)==state["counts"] and verify(frappe,state)==state["ledger"],"Independent native ledger mismatch")
        inv=state["invoice"]["invoice_id"];payment=state["payment"]["payment_id"]
        rows=[("invoice","Sales Invoice",inv,"Standard"),("payment","Payment Entry",payment,"Standard"),("receipt","Payment Entry",payment,"LIFELINE Synthetic Cash Receipt")]
        manifest=[]
        for label,doctype,name,fmt in rows:
            doc=frappe.get_doc(doctype,name)
            require(doc.company==COMPANY and doc.docstatus==1,"Submitted native voucher required")
            # Same native document and print format; no hand-authored reference.
            html=frappe.get_print(doctype,name,print_format=fmt,as_pdf=False,no_letterhead=1)
            require(isinstance(html,str) and 0<len(html)<=4*1024*1024,"Bounded actual native HTML required")
            native=frappe.get_print(doctype,name,print_format=fmt,as_pdf=True,no_letterhead=1)
            require(isinstance(native,bytes) and native.startswith(b"%PDF"),"Actual native reference PDF required")
            _,options=prepare_options(html,{})
            html_path=a.work/(label+".html");html_path.write_text(html)
            pdf_path=a.work/(label+"-reference.pdf");pdf_path.write_bytes(native)
            allowed={}
            for key in ("page-size","page-width","page-height","margin-top","margin-bottom","margin-left","margin-right","orientation"):
                if key in options:allowed[key]=options[key]
            required=[name,"15.00"]
            if label=="receipt":required.extend(["NOT FISCAL","TEST OUTPUT ONLY"])
            manifest.append({"label":label,"doctype":doctype,"print_format":fmt,"required":required,"native_options":allowed,"html_sha256":sha(html_path),"reference_sha256":sha(pdf_path)})
        require(count(frappe)==state["counts"] and verify(frappe,state)==state["ledger"],"PDF generation changed financial readback")
        (a.work/"manifest.json").write_text(json.dumps(manifest,indent=2))
        print(json.dumps({"classification":"NATIVE_PDF_REFERENCE_GENERATION","documents":len(manifest),"release_authorized":False}))
    finally:frappe.db.rollback();frappe.destroy()
def manifest(a):
    path=a.work/"manifest.json"
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=65536,"Bounded native manifest required")
    rows=json.loads(path.read_text())
    require(isinstance(rows,list) and len(rows)==len(LABELS) and all(isinstance(row,dict) for row in rows),"All three native documents required")
    require({row.get("label") for row in rows}==LABELS,"Exact unique invoice, payment and receipt required")
    return rows


def reference_file(a,item):
    path=a.work/(item["label"]+"-reference.pdf")
    require(path.is_file() and not path.is_symlink(),"Actual native reference required")
    require(sha(path)==item["reference_sha256"],"Reference bytes changed")
    return path


def verify_reference(a):
    from verify_financial_pdf import extract,compare
    reports=[]
    for item in manifest(a):
        doc=extract(reference_file(a,item))
        # A self-comparison checks the independent terms only. It is never
        # presented as renderer parity or a candidate renderer result.
        result=compare(doc,doc,item["required"])
        reports.append({"document":item["label"],"sha256":doc["sha256"],
                        "pages":len(doc["pages"]),"required_terms_pass":result["pass"],
                        "failures":result["failures"]})
    report={"classification":"ACTUAL_NATIVE_REFERENCE_ORACLE_ONLY","documents":reports,
            "all_pass":all(row["required_terms_pass"] for row in reports),
            "candidate_renderer":"NOT_RUN","visual_inspection":"NOT_RUN",
            "renderer_security":"NOT_RUN","release_authorized":False}
    print(json.dumps(report,indent=2));raise SystemExit(0 if report["all_pass"] else 1)


def compare(a):
    from verify_financial_pdf import extract,compare
    rows=[]
    for item in manifest(a):
        label=item["label"];ref=reference_file(a,item)
        candidate=a.work/(label+"-candidate.pdf")
        require(candidate.is_file() and not candidate.is_symlink(),"Actual candidate PDF required")
        r=compare(extract(ref),extract(candidate),item["required"])
        rows.append({"document":label,"result":r})
    report={"classification":"ACTUAL_NATIVE_FINANCIAL_PDF_PARITY","documents":rows,"all_pass":all(r["result"]["pass"] for r in rows),"release_authorized":False,"visual_inspection":"NOT_RUN"}
    print(json.dumps(report,indent=2));raise SystemExit(0 if report["all_pass"] else 1)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("extract","verify_reference","compare"));p.add_argument("--bench",type=pathlib.Path,required=True);p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--state",type=pathlib.Path,required=True);a=p.parse_args();guard(a);globals()[a.phase](a)
