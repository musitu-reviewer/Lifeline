"""Native PDFKit-free acceptance on a disposable, real publisher site.

The expected input is the previously qualified native synthetic financial state.
No real customer, payment provider or printer is contacted.
"""
import argparse
import base64
import hashlib
import importlib.metadata as md
import importlib.util
import io
import json
import os
import pathlib
import re
import secrets
from github_qualification_context import native_runtime
from native_durability import SITE, COMPANY, ACTOR, count, verify
from native_financial_renderer_trial import native_print_workdir

def require(ok,message):
    if not ok: raise ValueError(message)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sites-path",type=pathlib.Path,required=True)
    p.add_argument("--state",type=pathlib.Path,required=True)
    p.add_argument("--out",type=pathlib.Path,required=True)
    a=p.parse_args()
    mode=os.environ.get("LIFELINE_RUNTIME_MODE","publisher")
    require((mode,os.environ.get("GITHUB_WORKFLOW"),os.environ.get("GITHUB_JOB")) in {
        ("publisher","Hospitality V4 native PDFKit removal qualification","native_erpnext_baseline"),
        ("ubuntu-combined","Hospitality V4 Ubuntu patched service image integration","exact_python_install"),
    },"Exact synthetic workflow required")
    if mode=="ubuntu-combined":
        require(os.environ.get("LIFELINE_QUALIFICATION_MODE","financial")=="financial","Exact financial acceptance mode required")
    require(os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.getuid()!=0 and os.getgid()!=0,"Restricted runner required")
    require(a.sites_path.resolve()==pathlib.Path(native_runtime(os.environ))/"sites","Exact native runtime required")
    require(a.state.parent.name=="durable" and a.state.parent.parent.name.startswith("lifeline-native."),"Exact synthetic state required")
    require(a.out.parent==a.state.parent and a.out.name=="renderer-output","Exact evidence destination required")
    cfg=json.loads((a.sites_path/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg["db_host"]=="127.0.0.1" and int(cfg["db_port"])==13306,"Synthetic local database required")
    require(importlib.util.find_spec("pdfkit") is None,"PDFKit module remains installed")
    require(not any(re.sub(r"[-_.]+","-",d.metadata["Name"]).lower()=="pdfkit" for d in md.distributions() if d.metadata.get("Name")),"PDFKit distribution remains installed")
    require(md.version("frappe")=="16.65.0+lifeline.pdf2" and md.version("erpnext")=="16.63.0" and md.version("plutoprint")=="0.23.0","Exact source versions required")
    import frappe
    from pypdf import PdfReader,PdfWriter
    from frappe.utils import pdf
    from lifeline_hospitality import accounting
    state=json.loads(a.state.read_text())
    frappe.init(site=SITE,sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Synthetic company required")
        before=count(frappe);ledger=verify(frappe,state)
        # Exercise the historic default and explicit legacy selector. The
        # migrated API must route both to the supported renderer itself.
        frappe.db.set_single_value("Print Settings","pdf_generator","wkhtmltopdf")
        frappe.db.set_single_value("Print Settings","pdf_page_size","A4")
        frappe.db.set_single_value("Print Settings","send_print_as_pdf",1)
        frappe.db.commit()
        frappe.set_user(ACTOR)
        frappe.local.conf.host_name="http://127.0.0.1:18888"
        password=secrets.token_urlsafe(32)
        rows={}
        def inspect(data,name,pages,terms=(),secret=None):
            require(isinstance(data,bytes) and data.startswith(b"%PDF-") and len(data)<20*1024*1024,"Invalid native PDF")
            reader=PdfReader(io.BytesIO(data),strict=True)
            if secret:
                require(reader.is_encrypted and reader.decrypt("invalid-synthetic-password")==0 and reader.decrypt(secret)!=0,"Encrypted PDF readback failed")
            else: require(not reader.is_encrypted,"Unexpected encrypted output")
            require(len(reader.pages)==pages,"Page count differs: "+name)
            text=" ".join(" ".join((page.extract_text() or "").split()) for page in reader.pages)
            for term in terms:
                pattern=r"(?<![A-Za-z0-9-])"+r"\s*".join(re.escape(c) for c in term)+r"(?![A-Za-z0-9-])"
                require(re.search(pattern,text),"Required text missing: "+name+" "+term)
            for page in reader.pages:
                require(abs(float(page.mediabox.width)-595.0)<=1 and abs(float(page.mediabox.height)-842.0)<=1,"Page geometry differs: "+name)
            return {"pages":pages,"sha256":hashlib.sha256(data).hexdigest(),"text_readback":"PASS","geometry":"PASS","encrypted":bool(secret)}
        docs=(("invoice","Sales Invoice",state["invoice"]["invoice_id"],1),("payment","Payment Entry",state["payment"]["payment_id"],2))
        with native_print_workdir(a.sites_path) as assets:
            from frappe.utils import get_bench_path,get_assets_json
            from frappe.utils.pdf_generator.page import read_local_resource
            require(pathlib.Path(get_bench_path()).resolve()==a.sites_path.parent.resolve(),"Native wheel bench root differs")
            manifest=json.loads((assets/"assets.json").read_text())
            # This is the fresh synthetic site's exact shared asset cache.
            # Force a genuine Frappe read of the manifest, not an injected map.
            frappe.client_cache.delete_value("assets_json",shared=True)
            native_manifest=get_assets_json()
            require(isinstance(native_manifest,dict),"Native Frappe asset manifest unavailable")
            readbacks={}
            for bundle in ("print_format.bundle.css","print.bundle.css","print.bundle.js"):
                url=manifest[bundle]
                require(native_manifest.get(bundle)==url,"Native Frappe bundle resolution differs: "+bundle)
                path=(assets/url.removeprefix("/assets/")).resolve()
                raw=read_local_resource("http://127.0.0.1:18888"+url)
                require(raw is not None and base64.b64decode(raw[0])==path.read_bytes(),"Exact native print asset differs: "+bundle)
                readbacks[bundle]=hashlib.sha256(path.read_bytes()).hexdigest()
            (a.out/"native-print-asset-readback.json").write_text(json.dumps(readbacks,indent=2)+"\n")
            writer=PdfWriter()
            for label,doctype,name,pages in docs:
                require(frappe.has_permission(doctype,ptype="read",doc=frappe.get_doc(doctype,name)),"Native read permission missing")
                frappe.local.form_dict=frappe._dict()
                data=frappe.get_print(doctype,name,as_pdf=True,no_letterhead=1)
                rows[label]=inspect(data,label,pages,(name,"15.00"))
                (a.out/(label+"-migrated.pdf")).write_bytes(data)
                frappe.local.form_dict=frappe._dict()
                explicit=frappe.get_print(doctype,name,as_pdf=True,no_letterhead=1,pdf_generator="wkhtmltopdf",password=password)
                rows[label+"_encrypted"]=inspect(explicit,label,pages,(name,"15.00"),password)
                frappe.local.form_dict=frappe._dict()
                prior=len(writer.pages)
                result=frappe.get_print(doctype,name,as_pdf=True,no_letterhead=1,output=writer)
                require(result is writer and len(writer.pages)-prior==pages,"Native writer append failed")
            stream=io.BytesIO();writer.write(stream)
            rows["merged"]=inspect(stream.getvalue(),"merged",3,(docs[0][2],docs[1][2],"15.00"))
            # Build the folio from the real authoritative application read,
            # not fabricated amounts. Exercise the direct legacy HTML entry.
            stay=state["stay"]
            folio=accounting.folio_summary(state["room"],stay["stay_id"],stay["revision"])
            require(folio["state"]=="SETTLED" and folio["billed_minor"]=="1500" and folio["outstanding_minor"]=="0" and folio["mutation"] is False,"Authoritative folio differs")
            from html import escape
            body="<h1>Guest folio</h1><p>"+escape(folio["invoice_id"])+"</p><p>USD 15.00</p><p>Outstanding USD 0.00</p>"
            raw="<html><head><meta charset='utf-8'></head><body>"+body+"</body></html>"
            frappe.local.form_dict=frappe._dict()
            rows["folio"]=inspect(pdf.get_pdf(raw),"folio",1,(folio["invoice_id"],"15.00","0.00"))
            (a.out/"folio-authoritative-readback.json").write_text(json.dumps(folio,indent=2)+"\n")
            # Public attachment API must render through the same migrated path.
            frappe.local.form_dict=frappe._dict()
            from frappe.utils.print_utils import attach_print
            attachment=attach_print(docs[0][1],docs[0][2],print_letterhead=False)
            rows["attached_invoice"]=inspect(attachment["fcontent"],"attachment",1,(docs[0][2],"15.00"))
            # Actual installed custom receipt and ERPNext statement download.
            receipt_format=frappe.get_doc("Print Format","LIFELINE Synthetic Cash Receipt")
            require(receipt_format.doc_type=="Payment Entry" and receipt_format.custom_format and not receipt_format.disabled,"Installed custom receipt required")
            frappe.local.form_dict=frappe._dict()
            receipt=frappe.get_print("Payment Entry",docs[1][2],print_format=receipt_format.name,as_pdf=True,no_letterhead=1)
            receipt_report=inspect(receipt,"custom receipt",1,(docs[1][2],docs[0][2],"15.00","NOT FISCAL"))
            (a.out/"custom-receipt-migrated.pdf").write_bytes(receipt)
            # Use only the native download API, never the email/send API.
            from erpnext.accounts.doctype.process_statement_of_accounts.process_statement_of_accounts import download_statements,get_statement_dict
            from frappe.utils import getdate,add_days
            frappe.set_user("manager@example.test")
            require(frappe.has_permission("Process Statement Of Accounts",ptype="create"),"Statement manager admission missing")
            invoice_doc=frappe.get_doc("Sales Invoice",docs[0][2])
            payment_doc=frappe.get_doc("Payment Entry",docs[1][2])
            customer=frappe.get_doc("Customer",invoice_doc.customer)
            require(customer.name=="LIFELINE SYNTHETIC GUEST","Statement customer not synthetic")
            statement=frappe.get_doc({"doctype":"Process Statement Of Accounts","company":COMPANY,
                "report":"General Ledger","from_date":add_days(min(getdate(invoice_doc.posting_date),getdate(payment_doc.posting_date)),-1),
                "to_date":max(getdate(invoice_doc.posting_date),getdate(payment_doc.posting_date)),
                "account":frappe.conf.lifeline_accounting_fixture["receivable_account"],
                "orientation":"Portrait","currency":"USD","categorize_by":"Categorize by Voucher",
                "enable_auto_email":0,"primary_mandatory":0,"include_ageing":0,
                "customers":[{"customer":customer.name,"customer_name":customer.customer_name}]})
            statement.name="LIFELINE SYNTHETIC STATEMENT QUALIFICATION"
            # ERPNext 16.63.0 uses Prompt naming for this DocType. Supply a
            # unique synthetic name through the normal document insertion API.
            statement_name="LIFELINE-SYNTHETIC-STATEMENT-"+secrets.token_hex(8)
            require(not frappe.db.exists(statement.doctype,statement_name),"Synthetic statement name already exists")
            statement.insert(set_name=statement_name)
            require(statement.name==statement_name,"Native statement name differs")
            statement.check_permission("read")
            native_rows=get_statement_dict(statement,get_statement_dict=True)[customer.name][0]
            from lifeline_hospitality import policy
            vouchers={r.get("voucher_no"):r for r in native_rows if r.get("voucher_no") in (docs[0][2],docs[1][2])}
            require(set(vouchers)=={docs[0][2],docs[1][2]},"Statement vouchers missing")
            require(policy.native_minor(vouchers[docs[0][2]]["debit"])==1500 and policy.native_minor(vouchers[docs[0][2]]["credit"])==0 and
                    policy.native_minor(vouchers[docs[1][2]]["credit"])==1500 and policy.native_minor(vouchers[docs[1][2]]["debit"])==0 and
                    policy.native_minor(native_rows[-1]["balance"])==0,"Native statement ledger differs")
            frappe.local.form_dict=frappe._dict()
            frappe.local.response=frappe._dict()
            download_statements(statement.name)
            statement_data=frappe.local.response.get("filecontent")
            statement_report=inspect(statement_data,"native statement",1,("STATEMENT OF ACCOUNTS",customer.name,docs[0][2],docs[1][2],"15.00","0.00"))
            (a.out/"native-statement-migrated.pdf").write_bytes(statement_data)
            frappe.set_user("Guest")
            denied_statement=False
            try:download_statements(statement.name)
            except frappe.PermissionError:denied_statement=True
            require(denied_statement,"Guest statement download accepted")
            frappe.set_user("Administrator")
            frappe.db.rollback()
            require(not frappe.db.exists("Process Statement Of Accounts",statement.name),"Synthetic statement fixture persisted")
            require(count(frappe)==before and verify(frappe,state)==ledger,"Supplemental printing mutated financial authority")
            supplemental={"classification":"SCOPED_NATIVE_CUSTOM_RECEIPT_AND_STATEMENT","custom_receipt":receipt_report,
                "statement":statement_report,"native_vouchers_and_balance":"PASS","statement_guest_denied":True,
                "statement_fixture_rolled_back":True,"financial_mutations":0,"physical_print":"NOT_RUN","release_authorized":False}
            (a.out/"native-custom-receipt-statement.json").write_text(json.dumps(supplemental,indent=2)+"\n")
            frappe.set_user(ACTOR)
            # Unsupported explicit renderer must fail closed, not silently
            # launch Chromium or wkhtmltopdf.
            frappe.local.form_dict=frappe._dict()
            denied=False
            try:frappe.get_print(docs[0][1],docs[0][2],as_pdf=True,pdf_generator="chrome")
            except frappe.ValidationError:denied=True
            require(denied,"Unsupported renderer was not denied")
            frappe.set_user("Guest");frappe.local.form_dict=frappe._dict()
            denied=False
            try:frappe.get_print(docs[0][1],docs[0][2],as_pdf=True,no_letterhead=1)
            except frappe.PermissionError:denied=True
            require(denied,"Unauthorized financial print accepted")
        frappe.set_user("Administrator")
        require(count(frappe)==before and verify(frappe,state)==ledger,"Printing mutated financial authority")
        report={"classification":"SCOPED_NATIVE_PDFKIT_FREE_FINANCIAL_PRINT","pdfkit_distribution_absent":True,"pdfkit_module_absent":True,"documents":rows,"guest_denied":True,"unsupported_renderer_denied":True,"financial_mutations":0,"physical_print":"NOT_RUN","release_authorized":False}
        (a.out/"pdfkit-free-native-report.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report))
    finally:
        frappe.db.rollback();frappe.destroy()

if __name__=="__main__":main()
