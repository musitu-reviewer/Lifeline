"""Opt-in synthetic golden-case runner. NOT a production migration or test harness substitute.
Run only on a freshly prepared disposable site with a new READY room and fixture users.
Requires operator-chosen test identities; uses native role/permission checks.
"""
import uuid
import datetime as dt
import frappe
from . import api, accounting, policy, shifts, receipts, tari

def smoke(room, receptionist, manager):
    api._gate()
    if receptionist==manager or not all(isinstance(u,str) and u.endswith("@example.test") for u in (receptionist,manager)):
        raise ValueError("distinct synthetic users required")
    prior=frappe.session.user
    if prior!="Administrator": frappe.throw("Qualification operator console required",frappe.PermissionError)
    evidence={}
    def key(): return uuid.uuid4().hex
    try:
        frappe.set_user(receptionist)
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
        k=key()
        s=api.check_in(room,due,k)
        assert s==api.check_in(room,due,k)
        # Changed payload with same key must fail. A savepoint is not an
        # assertion that all underlying native hooks have no hidden commits.
        frappe.db.savepoint("lifeline_replay_probe")
        try:
            api.check_in(room,(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=4)).isoformat(),k)
        except frappe.ValidationError:
            frappe.db.rollback(save_point="lifeline_replay_probe")
        else: raise AssertionError("Changed-payload replay accepted")
        evidence["room_replay"]="PASS"
        s=api.extend(room,s["stay_id"],s["revision"],(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=4)).isoformat(),key())
        shift=shifts.open_shift("1000",key())
        inv=accounting.create_invoice(room,s["stay_id"],s["revision"],key())
        payment_key=key()
        # Independent synthetic fixture oracle: USD 15.00, not an amount derived from GL.
        assert inv["amount_minor"]=="1500" and inv["currency"]=="USD"
        cfg=accounting._config()
        before_payments=frappe.db.count("Payment Entry",{"company":cfg["company"]})
        before_receipts=frappe.db.count("Lifeline Receipt Intent")
        pay=accounting.receive_cash(room,s["stay_id"],s["revision"],"1500",payment_key,shift["shift_id"])
        for _ in range(99):
            assert pay==accounting.receive_cash(room,s["stay_id"],s["revision"],"1500",payment_key,shift["shift_id"])
        assert frappe.db.count("Payment Entry",{"company":cfg["company"]})==before_payments+1
        assert frappe.db.count("Lifeline Receipt Intent")==before_receipts+1
        evidence["sequential_identical_payment_requests"]=100
        evidence["duplicate_payments_or_receipts"]=0
        # Run the independent native read-back oracle as the qualification operator.
        # This does not elevate permissions inside any application posting function.
        from .native_financial_evidence import verify_voucher
        def vector(debit,credit):
            return [
                {"account":debit,"account_currency":"USD","debit_minor":"1500","credit_minor":"0","account_debit_minor":"1500","account_credit_minor":"0"},
                {"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":"1500","account_debit_minor":"0","account_credit_minor":"1500"},
            ]
        frappe.set_user(prior)
        evidence["invoice_native_readback"]=verify_voucher("Sales Invoice",inv["invoice_id"],vector(cfg["receivable_account"],cfg["income_account"]),"0")
        evidence["payment_native_readback"]=verify_voucher("Payment Entry",pay["payment_id"],vector(cfg["cash_account"],cfg["receivable_account"]))
        frappe.set_user(receptionist)
        evidence["concurrent_replay"]="NOT_RUN"
        evidence["durable_restart"]="NOT_RUN"
        assert pay["invoice_id"]==inv["invoice_id"]
        assert policy.native_minor(frappe.get_doc("Sales Invoice",inv["invoice_id"],for_update=True).outstanding_amount)==0
        intent=frappe.get_doc("Lifeline Receipt Intent",pay["receipt_intent_id"])
        assert intent.payment==pay["payment_id"] and intent.state=="PENDING"
        close=shifts.close_shift(shift["shift_id"],str(1000+int(inv["amount_minor"])),key())
        assert close["state"]=="CLOSED"
        evidence["shift_and_receipt_intent"]="PASS"
        assert tari.read('{"tool":"rooms.list_available","args":{}}')["mutation"] is False
        evidence.update(native_invoice=inv["invoice_id"],native_payment=pay["payment_id"],native_cash_replay="PASS")
        s=api.checkout(room,s["stay_id"],s["revision"],key())
        assert s["state"]=="CHECKED_OUT"
        frappe.set_user(manager)
        for state in ("CLEANING","INSPECTION","READY"):
            assert api.housekeeping(room,state,key())["readiness"]==state
        evidence["explicit_checkout_and_housekeeping"]="PASS"
        # Keep this test non-persistent. Prove actual rollback and count before/after
        # from a separate connection in the real site qualification; not assumed.
        return {"classification":"SYNTHETIC","results":evidence,"rollback_requested":True}
    finally:
        frappe.db.rollback()
        frappe.set_user(prior)


def smoke_tenders(room,manager):
    """New disposable USD fixture only. Actual MariaDB/ERPNext run required."""
    api._gate()
    if not isinstance(manager,str) or not manager.endswith("@example.test"):
        raise ValueError("Synthetic manager required")
    prior=frappe.session.user
    if prior!="Administrator": frappe.throw("Qualification operator console required",frappe.PermissionError)
    def key(): return uuid.uuid4().hex
    try:
        frappe.set_user(manager)
        cfg=accounting._config()
        bank=accounting._bank_fixture(cfg)
        before_payments=frappe.db.count("Payment Entry",{"company":cfg["company"]})
        before_receipts=frappe.db.count("Lifeline Receipt Intent")
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
        stay=api.check_in(room,due,key())
        args={"room":room,"stay_id":stay["stay_id"],"revision":stay["revision"]}
        shift=shifts.open_shift("1000",key())
        invoice=accounting.create_invoice(**args,request_id=key())
        # Independent, fixed fixture oracle; do not derive the expected amounts from the posted invoice.
        total=1500; a=500; b=500; c=500
        assert invoice["amount_minor"]=="1500" and invoice["currency"]=="USD"
        k=key()
        first=accounting.receive_cash(**args,amount_minor=str(a),request_id=k,shift_id=shift["shift_id"])
        assert first["remaining_minor"]==str(total-a)
        assert first==accounting.receive_cash(**args,amount_minor=str(a),request_id=k,shift_id=shift["shift_id"])
        legs=[{"method":"CASH","amount_minor":str(b)},{"method":"BANK_RECORDED","amount_minor":str(c)}]
        k=key()
        second=accounting.receive_tenders(**args,legs=legs,request_id=k,shift_id=shift["shift_id"])
        assert second["remaining_minor"]=="0" and len(second["payments"])==2
        assert second==accounting.receive_tenders(**args,legs=legs,request_id=k,shift_id=shift["shift_id"])
        assert second["payments"][1]["provider_status"]=="NOT_VERIFIED"
        assert first["invoice_id"]==second["invoice_id"]==invoice["invoice_id"]
        expected_legs=[(first,"CASH",a,cfg["cash_account"],"NOT_APPLICABLE"),
                       (second["payments"][0],"CASH",b,cfg["cash_account"],"NOT_APPLICABLE"),
                       (second["payments"][1],"BANK_RECORDED",c,bank["account"],"NOT_VERIFIED")]
        assert len({leg["payment_id"] for leg,_,_,_,_ in expected_legs})==3
        assert len({leg["receipt_intent_id"] for leg,_,_,_,_ in expected_legs})==3
        assert frappe.db.count("Payment Entry",{"company":cfg["company"]})==before_payments+3
        assert frappe.db.count("Lifeline Receipt Intent")==before_receipts+3
        from .native_financial_evidence import verify_voucher
        def vector(debit,credit,n):
            n=str(n)
            return [
                {"account":debit,"account_currency":"USD","debit_minor":n,"credit_minor":"0","account_debit_minor":n,"account_credit_minor":"0"},
                {"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":n,"account_debit_minor":"0","account_credit_minor":n},
            ]
        # Administrator is solely the independent read-back operator, never the posting actor.
        frappe.set_user(prior)
        evidence={"invoice":verify_voucher("Sales Invoice",invoice["invoice_id"],vector(cfg["receivable_account"],cfg["income_account"],total),"0"),"payments":[]}
        for leg,method,minor,account,provider in expected_legs:
            assert leg["method"]==method and leg["amount_minor"]==str(minor) and leg["provider_status"]==provider
            intent=frappe.get_doc("Lifeline Receipt Intent",leg["receipt_intent_id"])
            assert intent.payment==leg["payment_id"] and intent.copy_no==0 and intent.state=="PENDING"
            evidence["payments"].append(verify_voucher("Payment Entry",leg["payment_id"],vector(account,cfg["receivable_account"],minor)))
        frappe.set_user(manager)
        assert policy.native_minor(frappe.get_doc("Sales Invoice",invoice["invoice_id"],for_update=True).outstanding_amount)==0
        close=shifts.close_shift(shift["shift_id"],str(1000+a+b),key())
        assert close["state"]=="CLOSED"
        return {"classification":"SYNTHETIC","partial":first,"split":second,"shift":close,"native_readback":evidence,"payment_ledger_rows":"NOT_INDEPENDENTLY_VERIFIED","rollback_requested":True}
    finally:
        frappe.db.rollback()
        frappe.set_user(prior)


def measure_due(room):
    """Read actual durable alert creation lag. UI and physical sound require separate witnesses."""
    api._gate()
    if frappe.session.user!="Administrator":
        frappe.throw("Operator console only",frappe.PermissionError)
    rows=frappe.db.sql("""SELECT s.name AS stay_id,a.name AS occurrence_id,s.due_at,a.creation,
          TIMESTAMPDIFF(MICROSECOND,s.due_at,a.creation) AS lag_us
          FROM `tabLifeline Stay` s JOIN `tabLifeline Alert` a
          ON a.stay=s.name AND a.revision=s.revision
          WHERE s.room=%s AND a.kind='OVERDUE' ORDER BY a.creation DESC LIMIT 101""",
          (api._key(room),),as_dict=True)
    if not rows or len(rows)>100: frappe.throw("Bounded actual alert evidence required")
    vals=[int(r.lag_us) for r in rows]
    return {"classification":"SYNTHETIC","samples":len(vals),"max_db_lag_us":max(vals),
            "all_db_lags_within_5s":all(0<=n<=5000000 for n in vals),
            "ui_delivery":"NOT_MEASURED","audio":"NOT_MEASURED","rows":rows}
