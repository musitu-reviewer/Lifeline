"""Synthetic receipt intents and one-use QZ transport admission; no financial posting."""
import uuid
import frappe
from . import api, policy

def _payment(name):
    from .accounting import _config, _bank_fixture, _gl_balanced
    cfg=_config()
    pe=frappe.get_doc("Payment Entry",name,for_update=True)
    pe.check_permission("read")
    if pe.docstatus!=1 or pe.company!=cfg["company"] or pe.party!=cfg["customer"] or pe.payment_type!="Receive" or pe.paid_to_account_currency!="USD":
        frappe.throw("Committed synthetic payment required")
    if pe.paid_from!=cfg["receivable_account"] or pe.paid_from_account_currency!="USD":
        frappe.throw("Unexpected receivable account")
    if pe.paid_to==cfg["cash_account"]:
        if pe.mode_of_payment!=cfg["cash_mode"]: frappe.throw("Unexpected cash mode")
    else:
        b=_bank_fixture(cfg)
        if pe.paid_to!=b["account"] or pe.mode_of_payment!=b["mode"]: frappe.throw("Unexpected bank mode")
    _gl_balanced("Payment Entry",pe.name,cfg["company"],pe.paid_to,cfg["receivable_account"],policy.native_minor(pe.received_amount))
    return pe

def create_original(payment,actor):
    oid=policy.fingerprint("RECEIPT_ORIGINAL",{"payment":payment})
    frappe.get_doc(dict(doctype="Lifeline Receipt Intent",intent_id=oid,payment=payment,
        copy_no=0,copy_sequence=0,state="PENDING",created_by=actor)).insert(ignore_permissions=True)
    return oid

def _access(d,actor):
    if d.created_by!=actor and not api.MANAGERS.intersection(frappe.get_roles(actor)):
        frappe.throw("Receipt intent scope denied",frappe.PermissionError)

def _locked(intent_id):
    return frappe.get_doc("Lifeline Receipt Intent",api._key(intent_id),for_update=True)

@frappe.whitelist(methods=["POST"])
def claim(intent_id,request_id):
    actor=api._authorize()
    iid=api._key(intent_id)
    def action():
        d=_locked(iid); _access(d,actor); pe=_payment(d.payment)
        attempt=uuid.uuid4().hex
        r=policy.receipt_event({"state":d.state,"attempt_id":d.attempt_id},"DISPATCH",attempt)
        d.state=r["state"]; d.attempt_id=attempt; d.attempt_actor=actor
        d.last_event_at=api._db_time(api._now()); d.save(ignore_permissions=True)
        return {"intent_id":iid,"attempt_id":attempt,"state":d.state,"payment_id":pe.name,
                "amount_minor":str(policy.native_minor(pe.received_amount)),"currency":"USD",
                "copy_no":d.copy_no,"classification":"SYNTHETIC","fiscal_status":"NOT_FISCAL",
                "transport":"OPERATOR_ONLY_NO_AUTOMATIC_DISPATCH"}
    return api._command("PRINT_CLAIM",request_id,{"intent_id":iid},actor,action)

@frappe.whitelist(methods=["POST"])
def report(intent_id,attempt_id,event,request_id):
    # No proven-not-submitted reset exposed: a new copy requires explicit manager review.
    actor=api._authorize(); iid=api._key(intent_id); aid=api._key(attempt_id)
    if event not in ("INTERRUPTED","OPERATOR_CONFIRMS","DRIVER_ACK"):
        frappe.throw("Print event not admitted")
    def action():
        d=_locked(iid); _access(d,actor)
        if d.attempt_actor!=actor: frappe.throw("Print attempt actor mismatch",frappe.PermissionError)
        if event=="DRIVER_ACK" and not d.transport_issued_at: frappe.throw("No transport admission")
        r=policy.receipt_event({"state":d.state,"attempt_id":d.attempt_id},event,aid)
        d.state=r["state"]; d.last_event_at=api._db_time(api._now()); d.save(ignore_permissions=True)
        return {"intent_id":iid,"state":d.state,"witness":"CLIENT_REPORTED_NOT_DEVICE_VERIFIED" if event=="DRIVER_ACK" else "STAFF_REPORTED_NOT_DEVICE_VERIFIED"}
    return api._command("PRINT_REPORT",request_id,{"intent_id":iid,"attempt_id":aid,"event":event},actor,action)

@frappe.whitelist(methods=["POST"])
def marked_copy(original_id,reason,request_id):
    actor=api._authorize(api.MANAGERS); oid=api._key(original_id)
    def action():
        d=_locked(oid)
        if d.copy_no!=0: frappe.throw("Original required")
        _payment(d.payment)
        why=policy.copy_reason(d.state,reason)
        seq=d.copy_sequence+1
        iid=policy.fingerprint("RECEIPT_COPY",{"original":oid,"copy_no":seq})
        frappe.get_doc(dict(doctype="Lifeline Receipt Intent",intent_id=iid,payment=d.payment,
            original_id=oid,copy_no=seq,copy_sequence=0,reason=why,state="PENDING",created_by=actor)).insert(ignore_permissions=True)
        d.copy_sequence=seq; d.save(ignore_permissions=True)
        return {"intent_id":iid,"copy_no":seq,"label":"COPY","state":"PENDING"}
    return api._command("PRINT_COPY",request_id,{"original_id":oid,"reason":reason},actor,action)

@frappe.whitelist(methods=["GET"])
def list_intents():
    actor=api._authorize()
    filters={} if api.MANAGERS.intersection(frappe.get_roles(actor)) else {"created_by":actor}
    rows=frappe.get_all("Lifeline Receipt Intent",filters=filters,fields=["name","payment","copy_no","state","attempt_id","attempt_actor","transport_issued_at"],order_by="creation desc",limit_page_length=51)
    if len(rows)>50: frappe.throw("Synthetic receipt view exceeds bounded scope")
    return rows

@frappe.whitelist(methods=["POST"])
def quarantine(intent_id,request_id):
    actor=api._authorize(api.MANAGERS); iid=api._key(intent_id)
    def action():
        d=_locked(iid)
        r=policy.receipt_event({"state":d.state,"attempt_id":d.attempt_id},"INTERRUPTED",d.attempt_id)
        d.state=r["state"]; d.last_event_at=api._db_time(api._now()); d.save(ignore_permissions=True)
        return {"intent_id":iid,"state":d.state,"witness":"MANAGER_QUARANTINE"}
    return api._command("PRINT_QUARANTINE",request_id,{"intent_id":iid},actor,action)


@frappe.whitelist(methods=["POST"])
def admit_qz(intent_id,attempt_id):
    # Non-replayable admission. Lost response means UNKNOWN; no resend.
    # Requires explicitly provisioned local QZ trust outside this application.
    actor=api._authorize(api.MANAGERS)
    cfg=frappe.conf.get("lifeline_qz_probe")
    if not isinstance(cfg,dict) or set(cfg)!={"enabled","printer"} or cfg["enabled"]!=1:
        frappe.throw("Synthetic QZ transport disabled")
    printer=cfg["printer"]
    if not isinstance(printer,str) or not 1<=len(printer)<=128 or any(ord(c)<32 for c in printer) or "TM-T20III" not in printer.upper():
        frappe.throw("Approved Epson queue required")
    d=_locked(api._key(intent_id)); _access(d,actor)
    aid=api._key(attempt_id)
    policy.transport_admission(d.state,d.attempt_id,aid,d.attempt_actor,actor,d.transport_issued_at)
    pe=_payment(d.payment)
    from .receipt_format import raw_receipt
    from .accounting import _config
    import base64
    method="CASH" if pe.paid_to==_config()["cash_account"] else "BANK_RECORDED"
    data=raw_receipt(pe.name,"USD",str(policy.native_minor(pe.received_amount)),d.copy_no,method)
    d.transport_issued_at=api._db_time(api._now()); d.save(ignore_permissions=True)
    return {"intent_id":d.name,"attempt_id":aid,"printer":printer,
            "payload_base64":base64.b64encode(data).decode("ascii"),"classification":"SYNTHETIC"}
