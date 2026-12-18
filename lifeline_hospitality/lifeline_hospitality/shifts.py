"""Single synthetic USD cash-account shift, native GL readback only.
No concurrent independent native posting admitted by this qualification fixture.
Closing remains a candidate until native GL concurrency/isolation is proven."""
import json
import frappe
from . import api, policy

def _config():
    from .accounting import _config
    return _config()

def _account_lock(cfg):
    # Lock the exact existing unique Account row on the current MariaDB
    # transaction before any command-key lookup. Do not rely on document
    # loading/caching semantics to acquire a durable transaction row lock.
    account=frappe.get_doc("Account",cfg["cash_account"])
    account.check_permission("read")
    rows=frappe.db.sql(
        "SELECT name FROM `tabAccount` WHERE name=%s FOR UPDATE",
        (cfg["cash_account"],))
    if len(rows)!=1 or rows[0][0]!=cfg["cash_account"]:
        frappe.throw("Cash account lock unavailable")
    # Scope remains the synthetic application; native independent posting
    # and unrelated command families are not qualified by this lock.

def _cash_balance(cfg):
    rows=frappe.db.sql("""SELECT debit,credit,account_currency FROM `tabGL Entry`
       WHERE company=%s AND account=%s AND is_cancelled=0 ORDER BY name LIMIT 10001 FOR UPDATE""",
       (cfg["company"],cfg["cash_account"]),as_dict=True)
    if len(rows)>10000: frappe.throw("Synthetic GL scope exceeded")
    if any(r.account_currency!="USD" for r in rows): frappe.throw("Unexpected cash account currency")
    return sum(policy.native_minor(r.debit)-policy.native_minor(r.credit) for r in rows)

def locked_open(shift_id,actor,cfg):
    _account_lock(cfg)
    s=frappe.get_doc("Lifeline Shift",api._key(shift_id),for_update=True)
    if s.cashier!=actor or s.state!="OPEN" or s.company!=cfg["company"] or s.cash_account!=cfg["cash_account"]:
        frappe.throw("Current cashier shift required",frappe.PermissionError)
    return s

@frappe.whitelist(methods=["POST"])
def open_shift(opening_minor,request_id):
    actor=api._authorize()
    from .finance_guard import acquire
    acquire(frappe.db,frappe.local.site)
    cfg=_config(); opening=str(policy.amount(opening_minor,"USD"))
    _account_lock(cfg)
    def action():
        if frappe.db.sql("""SELECT name FROM `tabLifeline Shift` WHERE company=%s AND cash_account=%s
              AND state IN ('OPEN','REVIEW_REQUIRED') LIMIT 1 FOR UPDATE""",(cfg["company"],cfg["cash_account"])):
            frappe.throw("Existing shift requires closure or review")
        s=frappe.get_doc(dict(doctype="Lifeline Shift",cashier=actor,company=cfg["company"],
           cash_account=cfg["cash_account"],state="OPEN",opened_at=api._db_time(api._now()),
           opening_minor=opening,opening_native_minor=str(_cash_balance(cfg)))).insert(ignore_permissions=True)
        return {"shift_id":s.name,"state":"OPEN","opening_minor":opening,"currency":"USD"}
    return api._command("SHIFT_OPEN",request_id,{"opening_minor":opening,"company":cfg["company"],"cash_account":cfg["cash_account"]},actor,action)

def link_payment(shift,payment):
    frappe.get_doc(dict(doctype="Lifeline Shift Payment",payment=payment,shift=shift.name)).insert(ignore_permissions=True)

@frappe.whitelist(methods=["POST"])
def close_shift(shift_id,counted_minor,request_id,reason=""):
    actor=api._authorize()
    from .finance_guard import acquire
    acquire(frappe.db,frappe.local.site)
    cfg=_config(); sid=api._key(shift_id)
    counted=str(policy.amount(counted_minor,"USD"))
    if not isinstance(reason,str) or len(reason)>240: frappe.throw("Invalid close reason")
    # Keep payment and shift-close operations in the same lock order.
    _account_lock(cfg)
    def action():
        s=locked_open(sid,actor,cfg)
        links=frappe.db.sql("""SELECT payment FROM `tabLifeline Shift Payment` WHERE shift=%s
             ORDER BY payment FOR UPDATE""",(sid,),as_dict=True)
        values=[]
        from .accounting import _gl_balanced, _bank_fixture, _require_stay_customer, _verify_invoice, _billed_rate
        for link in links:
            pe=frappe.get_doc("Payment Entry",link.payment,for_update=True); pe.check_permission("read")
            # Preserve the existing synthetic site/customer guard. Resolve the
            # financial identity from the actual allocated invoice and unique stay.
            refs=pe.references
            if len(refs)!=1 or refs[0].reference_doctype!="Sales Invoice" or not refs[0].reference_name:
                frappe.throw("Native payment requires one guest-bound invoice")
            inv=frappe.get_doc("Sales Invoice",refs[0].reference_name,for_update=True)
            inv.check_permission("read")
            bindings=frappe.db.sql("""SELECT name FROM `tabLifeline Stay` WHERE sales_invoice=%s
                     ORDER BY name LIMIT 2 FOR UPDATE""",(inv.name,),as_dict=True)
            if len(bindings)!=1: frappe.throw("Native invoice must belong to one stay")
            stay=frappe.get_doc("Lifeline Stay",bindings[0].name,for_update=True)
            _require_stay_customer(stay,cfg)
            _verify_invoice(inv,cfg,_billed_rate(stay))
            minor=policy.verify_guest_bound_payment(dict(pe.as_dict()),dict(inv.as_dict()),[dict(stay.as_dict())],cfg["company"],cfg["receivable_account"])
            if pe.paid_to==cfg["cash_account"]:
                if pe.mode_of_payment!=cfg["cash_mode"]: frappe.throw("Native cash mode mismatch")
                values.append(minor)
            else:
                bank=_bank_fixture(cfg)
                if pe.paid_to!=bank["account"] or pe.mode_of_payment!=bank["mode"]: frappe.throw("Native bank mode mismatch")
            _gl_balanced("Payment Entry",pe.name,cfg["company"],pe.paid_to,cfg["receivable_account"],minor)
        result=policy.reconcile_shift(s.opening_minor,counted,values,_cash_balance(cfg)-int(s.opening_native_minor))
        if result["state"]=="REVIEW_REQUIRED" and not reason.strip():
            frappe.throw("Discrepancy requires reason")
        s.state=result["state"]; s.closed_at=api._db_time(api._now()); s.close_reason=reason.strip()
        s.result_json=json.dumps(result,sort_keys=True); s.save(ignore_permissions=True)
        return {"shift_id":sid,"currency":"USD","classification":"SYNTHETIC",**result}
    return api._command("SHIFT_CLOSE",request_id,{"shift_id":sid,"counted_minor":counted,"reason":reason},actor,action)

@frappe.whitelist(methods=["GET"])
def current_shift():
    actor=api._authorize()
    rows=frappe.get_all("Lifeline Shift",filters={"cashier":actor,"state":["in",["OPEN","REVIEW_REQUIRED"]]},
        fields=["name","state","opening_minor","result_json"],limit_page_length=2)
    if len(rows)>1: frappe.throw("Ambiguous shift")
    return rows[0] if rows else None
