"""Native Frappe integration candidate. Hard-locked to a disposable site.
No financial posting, printer dispatch, external provider, or AI execution."""
import datetime as dt
import json
import re
import hashlib
import frappe
from . import policy

RECEPTION = {"Lifeline Reception", "Lifeline Manager"}
MANAGERS = {"Lifeline Manager"}

def _gate():
    if (frappe.local.site != "lifeline-v4.test" or
        frappe.conf.get("lifeline_synthetic_demo") != 1 or
        frappe.db.get_single_value("System Settings", "time_zone") != "UTC"):
        frappe.throw("Synthetic qualification site required", frappe.PermissionError)

def _authorize(roles=RECEPTION):
    _gate()
    actor = frappe.session.user
    if actor in ("Guest", "Administrator") or not roles.intersection(frappe.get_roles(actor)):
        frappe.throw("LIFELINE role required", frappe.PermissionError)
    return actor

def _fixture_guest(customer=None):
    # Only the existing, explicitly admitted native synthetic Customer is available.
    # Never create a Customer from browser input or accept production guest data.
    _gate()
    cfg=frappe.conf.get("lifeline_accounting_fixture")
    approved="LIFELINE SYNTHETIC GUEST"
    if (not isinstance(cfg,dict) or cfg.get("company")!="LIFELINE SYNTHETIC" or
        cfg.get("customer")!=approved or (customer is not None and customer!=approved)):
        frappe.throw("Approved synthetic guest required",frappe.PermissionError)
    doc=frappe.get_doc("Customer",approved)
    doc.check_permission("read")
    if doc.name!=approved or int(doc.get("disabled") or 0)!=0:
        frappe.throw("Approved native guest unavailable",frappe.PermissionError)
    return doc.name

def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")

def _db_time(s):
    return dt.datetime.fromisoformat(policy.stamp(s).replace("Z","+00:00")).replace(tzinfo=None)

def _api_time(s):
    if isinstance(s,str): s=dt.datetime.fromisoformat(s)
    if s.tzinfo is None: s=s.replace(tzinfo=dt.timezone.utc)
    return s.astimezone(dt.timezone.utc).isoformat().replace("+00:00","Z")

def _stay(doc):
    return dict(room=doc.room,state=doc.state,revision=doc.revision,
                started_at=_api_time(doc.started_at),due_at=_api_time(doc.due_at))

def _key(v):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",v):
        frappe.throw("Invalid identifier")
    return v

def _revision(v):
    return policy.parse_revision(v)

def _command(operation, request_id, payload, actor, action):
    from .command_claim import execute
    cid=policy.fingerprint(operation,{"key":_key(request_id)})
    phash=policy.fingerprint(operation,payload)
    # Only our synthetic operational command DocType is claimed here; native
    # accounting postings remain standard ERPNext documents in this transaction.
    try:
        # Financial mutations must retain their connection admission up to
        # the command claim and result recording, including native hooks.
        if operation in ("INVOICE","RECEIVE_CASH","RECEIVE_TENDERS","SHIFT_OPEN","SHIFT_CLOSE"):
            from .finance_guard import require_held
            return execute(frappe.db,cid,operation,phash,actor,action,
                           assert_admitted=lambda:require_held(frappe.db))
        return execute(frappe.db, cid, operation, phash, actor, action)
    except policy.Conflict as exc:
        frappe.throw(str(exc))

def _locked_room(code):
    return frappe.get_doc("Lifeline Room",_key(code),for_update=True)

def _locked_active(room):
    if room.readiness!="OCCUPIED" or not room.active_stay:
        frappe.throw("No active occupancy")
    stay=frappe.get_doc("Lifeline Stay",room.active_stay,for_update=True)
    if stay.room!=room.name or stay.state!="ACTIVE":
        frappe.throw("Occupancy invariant violation")
    return stay

def _response(stay):
    r=_stay(stay)
    r["stay_id"]=stay.name
    r["guest_customer"]=stay.guest_customer
    if stay.tariff_quote_json: r["tariff_quote"]=json.loads(stay.tariff_quote_json)
    if stay.checked_out_at: r["checked_out_at"]=_api_time(stay.checked_out_at)
    return r

@frappe.whitelist(methods=["GET"])
def quote_stay(mode,hours=None):
    _authorize()
    from .tariff import duration_quote
    return duration_quote(frappe.conf.get("lifeline_duration_tariffs"),mode,hours,_now())

@frappe.whitelist(methods=["POST"])
def check_in(room, due_at, request_id, customer=None, tariff_quote=None):
    actor=_authorize(); code=_key(room); due=policy.stamp(due_at)
    guest=_fixture_guest(customer)
    payload={"room":code,"due_at":due}
    # Preserve legacy implicit synthetic request fingerprints; explicit selection is bound to the key.
    if customer is not None: payload["customer"]=guest
    if tariff_quote is not None:
        if isinstance(tariff_quote,str):
            if len(tariff_quote)>2048: frappe.throw("Quote too large")
            tariff_quote=json.loads(tariff_quote)
        if not isinstance(tariff_quote,dict): frappe.throw("Explicit quote required")
        payload["tariff_quote"]=tariff_quote
    def action():
        from .tariff import validate_duration_quote
        config=frappe.conf.get("lifeline_duration_tariffs")
        quote=None
        if config is not None or tariff_quote is not None:
            quote=validate_duration_quote(config,tariff_quote,_now())
            if due!=quote["due_at"]: frappe.throw("Deadline differs from approved quote")
        r=_locked_room(code)
        if r.readiness!="READY" or r.active_stay: frappe.throw("Room not ready")
        s=policy.check_in(code,due,_now())
        stay=frappe.get_doc(dict(doctype="Lifeline Stay",room=code,
              state=s["state"],revision=s["revision"],started_at=_db_time(s["started_at"]),
              due_at=_db_time(s["due_at"]),actor=actor,guest_customer=guest,
              tariff_quote_json=json.dumps(quote,sort_keys=True) if quote else None)).insert(ignore_permissions=True)
        r.active_stay=stay.name; r.readiness="OCCUPIED"
        r.save(ignore_permissions=True)
        return _response(stay)
    return _command("CHECK_IN",request_id,payload,actor,action)

@frappe.whitelist(methods=["POST"])
def extend(room, stay_id, revision, due_at, request_id):
    actor=_authorize(); code=_key(room); rev=_revision(revision); expected=_key(stay_id); due=policy.stamp(due_at)
    def action():
        r=_locked_room(code); stay=_locked_active(r)
        policy.require_unbilled_extension(stay.sales_invoice)
        if stay.tariff_quote_json: frappe.throw("Priced stay extension requires a new approved quote; not admitted")
        s=policy.extend(policy.require_current_stay({**_stay(stay),"stay_id":stay.name},expected,rev),rev,due,_now())
        stay.revision=s["revision"]; stay.due_at=_db_time(s["due_at"]); stay.save(ignore_permissions=True)
        return _response(stay)
    return _command("EXTEND",request_id,{"room":code,"stay_id":expected,"revision":rev,"due_at":due},actor,action)

@frappe.whitelist(methods=["GET"])
def quote_extension(room,stay_id,revision,hours):
    _authorize(MANAGERS)
    from .tariff import extension_quote
    r=frappe.get_doc("Lifeline Room",_key(room))
    if r.readiness!="OCCUPIED" or not r.active_stay:frappe.throw("No active occupancy")
    stay=frappe.get_doc("Lifeline Stay",r.active_stay)
    if stay.room!=r.name:frappe.throw("Occupancy invariant violation")
    rev=_revision(revision)
    policy.require_current_stay({**_stay(stay),"stay_id":stay.name},_key(stay_id),rev)
    policy.require_unbilled_extension(stay.sales_invoice)
    base=json.loads(stay.tariff_quote_json) if stay.tariff_quote_json else None
    if isinstance(hours,str) and re.fullmatch(r"[1-9][0-9]?",hours):hours=int(hours)
    return extension_quote(frappe.conf.get("lifeline_extension_tariff"),base,rev,hours,_now())

@frappe.whitelist(methods=["POST"])
def extend_priced(room,stay_id,revision,extension_quote,request_id):
    actor=_authorize(MANAGERS);code=_key(room);expected=_key(stay_id);rev=_revision(revision)
    if isinstance(extension_quote,str):
        if len(extension_quote)>2048:frappe.throw("Extension quote too large")
        extension_quote=json.loads(extension_quote)
    if not isinstance(extension_quote,dict):frappe.throw("Explicit extension quote required")
    payload={"room":code,"stay_id":expected,"revision":rev,"extension_quote":extension_quote}
    def action():
        from .tariff import apply_extension
        r=_locked_room(code);stay=_locked_active(r)
        policy.require_current_stay({**_stay(stay),"stay_id":stay.name},expected,rev)
        policy.require_unbilled_extension(stay.sales_invoice)
        base=json.loads(stay.tariff_quote_json) if stay.tariff_quote_json else None
        now=_now()
        snapshot=apply_extension(frappe.conf.get("lifeline_extension_tariff"),base,rev,extension_quote,now)
        if policy._time(base["due_at"])!=policy._time(_api_time(stay.due_at)):
            frappe.throw("Original tariff deadline differs from stay")
        result=policy.extend(_stay(stay),rev,snapshot["due_at"],now)
        stay.revision=result["revision"];stay.due_at=_db_time(result["due_at"])
        stay.tariff_quote_json=json.dumps(snapshot,sort_keys=True)
        stay.save(ignore_permissions=True)
        return _response(stay)
    return _command("EXTEND_PRICED",request_id,payload,actor,action)

@frappe.whitelist(methods=["POST"])
def checkout(room, stay_id, revision, request_id):
    actor=_authorize(); code=_key(room); rev=_revision(revision); expected=_key(stay_id)
    def action():
        r=_locked_room(code); stay=_locked_active(r)
        if not stay.sales_invoice: policy.require_settled_checkout(False,0,"0")
        inv=frappe.get_doc("Sales Invoice",stay.sales_invoice,for_update=True)
        inv.check_permission("read")
        from .accounting import _config, _verify_invoice, _billed_rate, _require_stay_customer
        cfg=_config()
        _require_stay_customer(stay,cfg)
        _verify_invoice(inv,cfg,_billed_rate(stay))
        policy.require_settled_checkout(True,inv.docstatus,inv.outstanding_amount)
        s=policy.checkout(policy.require_current_stay({**_stay(stay),"stay_id":stay.name},expected,rev),rev,_now())
        stay.state=s["state"]; stay.revision=s["revision"]; stay.checked_out_at=_db_time(s["checked_out_at"])
        stay.save(ignore_permissions=True)
        r.active_stay=None; r.readiness="DIRTY"; r.save(ignore_permissions=True)
        return _response(stay)
    return _command("CHECKOUT",request_id,{"room":code,"stay_id":expected,"revision":rev},actor,action)

@frappe.whitelist(methods=["POST"])
def housekeeping(room, target, request_id):
    actor=_authorize(MANAGERS); code=_key(room)
    if target not in ("CLEANING","INSPECTION","READY"): frappe.throw("Invalid housekeeping state")
    def action():
        r=_locked_room(code)
        if r.active_stay or {"DIRTY":"CLEANING","CLEANING":"INSPECTION","INSPECTION":"READY"}.get(r.readiness)!=target:
            frappe.throw("Housekeeping transition denied")
        r.readiness=target; r.save(ignore_permissions=True)
        return {"room":code,"readiness":target}
    return _command("HOUSEKEEPING",request_id,{"room":code,"target":target},actor,action)

def scan_due():
    # Native Frappe scheduler. Redis transports a job only. Database state is
    # authoritative. This first candidate uses minute cadence, not V4's 5s SLO.
    _gate()
    rows=frappe.db.sql("""SELECT s.name,s.room FROM `tabLifeline Stay` s
        WHERE s.state='ACTIVE' AND s.due_at<=%s AND NOT EXISTS
        (SELECT 1 FROM `tabLifeline Alert` a WHERE a.stay=s.name AND a.revision=s.revision
         AND a.kind='OVERDUE')
        ORDER BY s.room,s.name LIMIT 100""",(_db_time(_now()),),as_dict=True)
    for row in rows:
        room=_locked_room(row.room)
        if room.active_stay!=row.name or room.readiness!="OCCUPIED": continue
        stay=_locked_active(room)
        occurrence=policy.alert(_stay(stay),_now())
        if occurrence is None: continue
        oid=policy.fingerprint("ALERT",{"stay":stay.name,**occurrence})
        if frappe.db.sql("SELECT name FROM `tabLifeline Alert` WHERE name=%s FOR UPDATE",(oid,)): continue
        frappe.get_doc(dict(doctype="Lifeline Alert",occurrence_id=oid,stay=stay.name,
            room=room.name,revision=occurrence["revision"],kind=occurrence["kind"],
            due_at=_db_time(occurrence["due_at"]))).insert(ignore_permissions=True)

@frappe.whitelist(methods=["GET"])
def room_board():
    _authorize()
    rows=frappe.db.sql("""SELECT r.name AS room,r.room_label,r.capacity,r.readiness,
        s.name AS stay_id,s.state,s.revision,s.started_at,s.due_at,s.sales_invoice,s.guest_customer,s.tariff_quote_json
        FROM `tabLifeline Room` r LEFT JOIN `tabLifeline Stay` s ON s.name=r.active_stay
        ORDER BY r.name LIMIT 101""",as_dict=True)
    if len(rows)>100: frappe.throw("Synthetic board capacity exceeded")
    now=_now()
    for row in rows:
        snapshot=row.pop("tariff_quote_json",None)
        row.tariff_quoted=bool(snapshot)
        if snapshot:
            quote=json.loads(snapshot)
            row.grace_until=policy.stamp(quote["grace_until"])
            row.tariff_extended="extension_quote" in quote
        if row.stay_id:
            row.started_at=_api_time(row.started_at); row.due_at=_api_time(row.due_at)
            row.overdue=bool(policy.alert(dict(row),now))
        else: row.overdue=False
    return {"server_utc":now,"rooms":rows,"classification":"SYNTHETIC","guest_choices":[{"id":_fixture_guest(),"label":"Synthetic guest (test only)"}],"financial_posting_enabled":False,"synthetic_cash_candidate":True,"duration_tariffs_enabled":frappe.conf.get("lifeline_duration_tariffs") is not None,"extension_tariff_enabled":frappe.conf.get("lifeline_extension_tariff") is not None}

@frappe.whitelist(methods=["GET"])
def current_alerts():
    _authorize()
    return frappe.db.sql("""SELECT a.name AS occurrence_id,a.room,a.revision,a.kind,a.due_at
        FROM `tabLifeline Alert` a JOIN `tabLifeline Stay` s ON a.stay=s.name
        JOIN `tabLifeline Room` r ON r.name=s.room AND r.active_stay=s.name
        WHERE a.acknowledged=0 AND s.state='ACTIVE' AND s.revision=a.revision
        ORDER BY a.due_at,a.name LIMIT 100""",as_dict=True)

@frappe.whitelist(methods=["POST"])
def acknowledge(room, occurrence_id, request_id):
    actor=_authorize(); code=_key(room); oid=_key(occurrence_id)
    def action():
        r=_locked_room(code); stay=_locked_active(r)
        a=frappe.get_doc("Lifeline Alert",oid,for_update=True)
        if a.stay!=stay.name or a.revision!=stay.revision or a.room!=code:
            frappe.throw("Stale occurrence")
        if not a.acknowledged:
            a.acknowledged=1; a.acknowledged_by=actor; a.acknowledged_at=_db_time(_now())
            a.save(ignore_permissions=True)
        return {"occurrence_id":oid,"acknowledged":True}
    return _command("ACKNOWLEDGE",request_id,{"room":code,"occurrence_id":oid},actor,action)
