"""Inspect exact publisher source contracts for independently implemented native workflows.
No financial operation is executed. Only public upstream schema/signature metadata.
"""
import ast
import hashlib
import json
from pathlib import Path
import sys

BENCH=Path("/home/frappe/frappe-bench")
OUT=Path("native-contract-evidence")
SCHEMAS={
    "sales_invoice":("erpnext","erpnext/accounts/doctype/sales_invoice/sales_invoice.json",("is_return","return_against","update_outstanding_for_self","debit_to","currency","conversion_rate","outstanding_amount","items","posting_date","due_date","is_pos","disable_rounded_total")),
    "sales_invoice_item":("erpnext","erpnext/accounts/doctype/sales_invoice_item/sales_invoice_item.json",("item_code","qty","rate","amount","income_account","cost_center","sales_invoice_item")),
    "payment_entry":("erpnext","erpnext/accounts/doctype/payment_entry/payment_entry.json",("payment_type","party_type","party","paid_from","paid_to","paid_amount","received_amount","reference_no","reference_date","source_exchange_rate","target_exchange_rate","references","unallocated_amount","difference_amount","paid_from_account_currency","paid_to_account_currency")),
    "payment_entry_reference":("erpnext","erpnext/accounts/doctype/payment_entry_reference/payment_entry_reference.json",("reference_doctype","reference_name","allocated_amount","outstanding_amount","exchange_rate","total_amount")),
    "account":("erpnext","erpnext/accounts/doctype/account/account.json",("account_currency","account_type","company","is_group")),
}
APIS={
    "payment_entry":("erpnext","erpnext/accounts/doctype/payment_entry/payment_entry.py",("get_payment_entry","get_reference_details","set_paid_amount_and_received_amount","get_outstanding_reference_documents","validate_allocated_amount","set_exchange_rate","get_gl_entries")),
    "sales_invoice":("erpnext","erpnext/accounts/doctype/sales_invoice/sales_invoice.py",("make_sales_return","validate","validate_return_against","get_gl_entries","update_outstanding_amount")),
    "return_controller":("erpnext","erpnext/controllers/sales_and_purchase_return.py",("make_return_doc","validate_return","validate_quantity")),
    "print":("frappe","frappe/__init__.py",("get_print","get_attr")),
    "pdf":("frappe","frappe/utils/pdf.py",("get_pdf","prepare_options","get_file_data_from_writer")),
    "http":("frappe","frappe/app.py",("application","init_request","get_response")),
    "auth":("frappe","frappe/auth.py",("authenticate","login","validate_csrf_token","post_login")),
}

def fixed_file(app,rel):
    root=(BENCH/"apps"/app).resolve()
    path=(root/rel).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size>4*1024*1024:
        raise ValueError("Invalid publisher contract path "+rel)
    return path

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def schema(app,rel,fields):
    path=fixed_file(app,rel);data=json.loads(path.read_text())
    by_name={f.get("fieldname"):f for f in data.get("fields",[])}
    return {"source":rel,"sha256":digest(path),"doctype":data.get("name"),"fields":{name:{key:by_name[name].get(key) for key in ("fieldtype","options","default","reqd","read_only","depends_on","mandatory_depends_on")} for name in fields if name in by_name},"not_declared":[name for name in fields if name not in by_name]}

def api(app,rel,names):
    path=fixed_file(app,rel);raw=path.read_text();tree=ast.parse(raw);out={}
    for n in ast.walk(tree):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names:
            args=ast.unparse(n.args)
            doc=(ast.get_docstring(n) or "").splitlines()
            # Call graph and literal field references, not a copied implementation.
            calls=sorted({ast.unparse(x.func) for x in ast.walk(n) if isinstance(x,ast.Call)})
            field_refs=sorted({x.attr for x in ast.walk(n) if isinstance(x,ast.Attribute) and x.attr in {"is_return","return_against","update_outstanding_for_self","payment_type","allocated_amount","outstanding_amount","paid_amount","received_amount","source_exchange_rate","target_exchange_rate","party_account_currency","unallocated_amount","difference_amount","currency","conversion_rate","csrf_token"}})
            out.setdefault(n.name,[]).append({"signature":n.name+"("+args+")","lines":[n.lineno,n.end_lineno],"doc_summary":doc[0] if doc else None,"calls":calls[:120],"financial_fields":field_refs})
    return {"source":rel,"sha256":digest(path),"functions":out,"not_declared":[n for n in names if n not in out]}

def main():
    OUT.mkdir(exist_ok=True)
    report={"classification":"EXACT_PUBLISHER_NATIVE_CONTRACT_METADATA_ONLY","python":sys.version,"schemas":{},"apis":{},"native_financial_acceptance":"NOT_RUN","release_authorized":False}
    for key,args in SCHEMAS.items(): report["schemas"][key]=schema(*args)
    for key,args in APIS.items(): report["apis"][key]=api(*args)
    (OUT/"contracts.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"classification":report["classification"],"schemas":{k:{"source":v["source"],"sha256":v["sha256"],"fields":v["fields"],"not_declared":v["not_declared"]} for k,v in report["schemas"].items()},"apis":{k:{"source":v["source"],"sha256":v["sha256"],"functions":{n:[{"signature":x["signature"],"lines":x["lines"],"financial_fields":x["financial_fields"]} for x in fs] for n,fs in v["functions"].items()},"not_declared":v["not_declared"]} for k,v in report["apis"].items()}},indent=2))
if __name__=="__main__":main()
