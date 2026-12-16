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
        guest="LIFELINE SYNTHETIC GUEST"
        try:
            api.check_in(room,due,key(),customer="UNAPPROVED SYNTHETIC CUSTOMER")
        except frappe.PermissionError:
            pass
        else: raise AssertionError("Unapproved customer admitted")
        s=api.check_in(room,due,k,customer=guest)
        assert s==api.check_in(room,due,k,customer=guest)
        assert s["guest_customer"]==guest
        assert frappe.db.get_value("Lifeline Stay",s["stay_id"],"guest_customer")==guest
        board=api.room_board()
        assert board["guest_choices"]==[{"id":guest,"label":"Synthetic guest (test only)"}]
        assert [x["guest_customer"] for x in board["rooms"] if x["stay_id"]==s["stay_id"]]==[guest]
        evidence["native_guest_binding"]="PASS"
        # Changed payload with same key must fail. A savepoint is not an
        # assertion that all underlying native hooks have no hidden commits.
        frappe.db.savepoint("lifeline_replay_probe")
        try:
            api.check_in(room,(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=4)).isoformat(),k,customer=guest)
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
        assert frappe.db.get_value("Sales Invoice",inv["invoice_id"],"customer")==guest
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
        from .native_financial_evidence import verify_receivable
        evidence["payment_ledger_readback"]=verify_receivable(inv["invoice_id"],"1500",[{"payment_id":pay["payment_id"],"amount_minor":"1500"}],"0")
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
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=3)).isoformat()
        stay=api.check_in(room,due,key())
        args={"room":room,"stay_id":stay["stay_id"],"revision":stay["revision"]}
        shift=shifts.open_shift("1000",key())
        unbilled=accounting.folio_summary(**args)
        assert unbilled["state"]=="UNBILLED" and unbilled["outstanding_minor"] is None
        invoice=accounting.create_invoice(**args,request_id=key())
        # Independent fixed synthetic oracle, not derived from posted values.
        assert invoice["amount_minor"]=="1500" and invoice["currency"]=="USD"
        initial=accounting.folio_summary(**args)
        assert initial["state"]=="OUTSTANDING" and initial["billed_minor"]=="1500" and initial["outstanding_minor"]=="1500"
        assert initial["invoice_id"]==invoice["invoice_id"] and initial["mutation"] is False
        total=1500; a=b=c=500
        k=key()
        first=accounting.receive_cash(**args,amount_minor=str(a),request_id=k,shift_id=shift["shift_id"])
        assert first["remaining_minor"]==str(total-a)
        partial_folio=accounting.folio_summary(**args)
        assert partial_folio["state"]=="OUTSTANDING" and partial_folio["outstanding_minor"]=="1000"
        assert first==accounting.receive_cash(**args,amount_minor=str(a),request_id=k,shift_id=shift["shift_id"])
        legs=[{"method":"CASH","amount_minor":str(b)},{"method":"BANK_RECORDED","amount_minor":str(c)}]
        k=key()
        second=accounting.receive_tenders(**args,legs=legs,request_id=k,shift_id=shift["shift_id"])
        assert second["remaining_minor"]=="0" and len(second["payments"])==2
        settled_folio=accounting.folio_summary(**args)
        assert settled_folio["state"]=="SETTLED" and settled_folio["outstanding_minor"]=="0"
        assert second==accounting.receive_tenders(**args,legs=legs,request_id=k,shift_id=shift["shift_id"])
        assert second["payments"][1]["provider_status"]=="NOT_VERIFIED"
        assert policy.native_minor(frappe.get_doc("Sales Invoice",invoice["invoice_id"],for_update=True).outstanding_amount)==0
        from .native_financial_evidence import verify_voucher, verify_receivable
        def vector(debit,credit,minor):
            value=str(minor)
            return [{"account":debit,"account_currency":"USD","debit_minor":value,"credit_minor":"0","account_debit_minor":value,"account_credit_minor":"0"},
                    {"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":value,"account_debit_minor":"0","account_credit_minor":value}]
        payments=[first,*second["payments"]]
        assert len({p["payment_id"] for p in payments})==3
        assert [p["amount_minor"] for p in payments]==["500"]*3
        assert [p["method"] for p in payments]==["CASH","CASH","BANK_RECORDED"]
        frappe.set_user(prior)
        invoice_gl=verify_voucher("Sales Invoice",invoice["invoice_id"],vector(cfg["receivable_account"],cfg["income_account"],1500),"0")
        payment_gl=[verify_voucher("Payment Entry",p["payment_id"],vector(account,cfg["receivable_account"],500)) for p,account in zip(payments,[cfg["cash_account"],cfg["cash_account"],bank["account"]],strict=True)]
        allocations=verify_receivable(invoice["invoice_id"],"1500",[{"payment_id":p["payment_id"],"amount_minor":"500"} for p in payments],"0")
        frappe.set_user(manager)
        close=shifts.close_shift(shift["shift_id"],str(1000+a+b),key())
        assert close["state"]=="CLOSED"
        return {"classification":"SYNTHETIC","partial":first,"split":second,"shift":close,"independent_invoice_gl":invoice_gl,"independent_payment_gl":payment_gl,"independent_allocations":allocations,"native_folio_readback":{"unbilled":unbilled,"initial":initial,"partial":partial_folio,"settled":settled_folio},"rollback_requested":True}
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


def smoke_duration_tariffs(room, manager):
    """Exercise approved synthetic quote -> native stay -> invoice with exact values."""
    api._gate()
    prior=frappe.session.user
    if prior!="Administrator" or not isinstance(manager,str) or not manager.endswith("@example.test"):
        frappe.throw("Qualification operator and synthetic manager required",frappe.PermissionError)
    cfg={"version":"SYNTHETIC-V1","currency":"USD","hourly_minor":"500","overnight_minor":"2400",
         "max_hourly_hours":12,"overnight_start":"00:01","overnight_checkout":"00:00","grace_minutes":10}
    sentinel=object(); old=frappe.conf.get("lifeline_duration_tariffs",sentinel)
    try:
        frappe.conf["lifeline_duration_tariffs"]=cfg
        frappe.set_user(manager)
        results=[]
        for mode,hours,expected in (("HOURLY",3,"1500"),("OVERNIGHT",None,"2400")):
            # Each case rolls back completely before reusing the same disposable room.
            quote=api.quote_stay(mode,hours)
            assert quote["amount_minor"]==expected
            s=api.check_in(room,quote["due_at"],uuid.uuid4().hex,
                           customer="LIFELINE SYNTHETIC GUEST",tariff_quote=quote)
            assert s["tariff_quote"]==quote
            stored=frappe.get_doc("Lifeline Stay",s["stay_id"])
            assert policy._time(api._api_time(stored.due_at))==policy._time(quote["due_at"])
            inv=accounting.create_invoice(room,s["stay_id"],s["revision"],uuid.uuid4().hex)
            assert inv["amount_minor"]==expected
            folio=accounting.folio_summary(room,s["stay_id"],s["revision"])
            assert folio["billed_minor"]==expected and folio["outstanding_minor"]==expected
            results.append({"mode":mode,"native_amount_minor":expected,"currency":"USD","snapshot_match":True})
            frappe.db.rollback()
        return {"classification":"SYNTHETIC_DURATION_TARIFF_NATIVE","results":results,"release_authorized":False}
    finally:
        frappe.db.rollback()
        frappe.set_user(prior)
        if old is sentinel: frappe.conf.pop("lifeline_duration_tariffs",None)
        else: frappe.conf["lifeline_duration_tariffs"]=old


def smoke_alert_lifecycle(room, receptionist):
    """Direct native due scan and read-only Tari fallback; not RQ or physical audio SLO."""
    import time
    api._gate()
    prior=frappe.session.user
    if prior!="Administrator" or not isinstance(receptionist,str) or not receptionist.endswith("@example.test"):
        frappe.throw("Qualification operator and synthetic receptionist required",frappe.PermissionError)
    def key(): return uuid.uuid4().hex
    def deadline(): return (dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=3)).isoformat()
    def wait_due(due):
        limit=time.monotonic()+8
        while policy._time(api._now())<policy._time(due):
            if time.monotonic()>=limit: raise AssertionError("Deadline did not arrive")
            time.sleep(0.05)
    def current():
        return [a for a in api.current_alerts() if a["room"]==room]
    def snapshot_counts():
        return {kind:frappe.db.count(kind) for kind in ("Lifeline Command","Lifeline Alert","Sales Invoice","Payment Entry")}
    try:
        frappe.set_user(receptionist)
        stay=api.check_in(room,deadline(),key(),customer="LIFELINE SYNTHETIC GUEST")
        api.scan_due()
        assert not current(), "Premature occurrence"
        wait_due(stay["due_at"])
        api.scan_due()
        api.scan_due()
        active=current()
        assert len(active)==1 and active[0]["revision"]==stay["revision"]
        first=active[0]["occurrence_id"]
        before=snapshot_counts()
        read=tari.offline_text("Show due rooms")
        assert read["mode"]=="OFFLINE_TEXT_ONLY" and read["mutation"] is False and room in read["rooms"]
        assert tari.offline_text("Checkout room")["status"]=="ABSTAIN"
        assert snapshot_counts()==before, "Tari performed a mutation"
        board=api.room_board()
        row=next(r for r in board["rooms"] if r["room"]==room)
        assert row["readiness"]=="OCCUPIED" and row["overdue"] is True
        stay=api.extend(room,stay["stay_id"],stay["revision"],deadline(),key())
        assert not current(), "Old occurrence remains actionable after extension"
        frappe.db.savepoint("stale_alert_probe")
        try:
            api.acknowledge(room,first,key())
        except frappe.ValidationError:
            frappe.db.rollback(save_point="stale_alert_probe")
        else: raise AssertionError("Stale alert was acknowledged")
        wait_due(stay["due_at"])
        api.scan_due()
        api.scan_due()
        active=current()
        assert len(active)==1 and active[0]["revision"]==stay["revision"]
        second=active[0]["occurrence_id"]
        assert second!=first
        ack=key()
        assert api.acknowledge(room,second,ack)==api.acknowledge(room,second,ack)
        assert not current()
        assert frappe.db.count("Lifeline Alert",{"stay":stay["stay_id"]})==2
        assert frappe.db.get_value("Lifeline Room",room,"readiness")=="OCCUPIED"
        assert not frappe.db.count("Sales Invoice") and not frappe.db.count("Payment Entry")
        return {"classification":"SCOPED_NATIVE_DIRECT_ALERT_AND_OFFLINE_TEXT",
                "premature_alert":"DENIED","distinct_revision_occurrences":2,"duplicate_occurrences":0,
                "stale_acknowledgment":"DENIED","ack_replay":"PASS","overdue_remains_occupied":True,
                "offline_read":"PASS","offline_mutation":"DENIED","worker_delivery":"NOT_MEASURED",
                "ui_delivery":"NOT_MEASURED","physical_audio":"NOT_MEASURED","release_authorized":False}
    finally:
        frappe.db.rollback()
        frappe.set_user(prior)


def smoke_incremental_extension(room,manager,receptionist):
    api._gate()
    prior=frappe.session.user
    if prior!="Administrator" or manager==receptionist or not all(isinstance(x,str) and x.endswith("@example.test") for x in (manager,receptionist)):
        frappe.throw("Synthetic operator required",frappe.PermissionError)
    sentinel=object()
    configs={"lifeline_duration_tariffs":{"version":"SYNTHETIC-V1","currency":"USD","hourly_minor":"500","overnight_minor":"2400","max_hourly_hours":12,"overnight_start":"00:01","overnight_checkout":"00:00","grace_minutes":10},
             "lifeline_extension_tariff":{"version":"SYNTHETIC-EXT-1","currency":"USD","hourly_minor":"600","max_additional_hours":4}}
    previous={k:frappe.conf.get(k,sentinel) for k in configs}
    try:
        frappe.conf.update(configs)
        frappe.set_user(manager)
        base=api.quote_stay("HOURLY",3)
        stay=api.check_in(room,base["due_at"],uuid.uuid4().hex,customer="LIFELINE SYNTHETIC GUEST",tariff_quote=base)
        sid=stay["stay_id"]
        frappe.set_user(receptionist)
        try:api.quote_extension(room,sid,1,2)
        except frappe.PermissionError:pass
        else:raise AssertionError("Receptionist approved incremental charge")
        frappe.set_user(manager)
        quote=api.quote_extension(room,sid,1,2)
        assert quote["additional_minor"]=="1200" and quote["total_minor"]=="2700"
        key=uuid.uuid4().hex
        extended=api.extend_priced(room,sid,1,quote,key)
        assert extended["revision"]==2 and extended["tariff_quote"]["base_quote"]==base
        assert extended["tariff_quote"]["extension_quote"]==quote
        assert api.extend_priced(room,sid,1,quote,key)==extended
        assert frappe.db.count("Sales Invoice")==0 and frappe.db.count("Payment Entry")==0
        inv=accounting.create_invoice(room,sid,2,uuid.uuid4().hex)
        assert inv["amount_minor"]=="2700"
        folio=accounting.folio_summary(room,sid,2)
        assert folio["billed_minor"]=="2700" and folio["outstanding_minor"]=="2700"
        try:api.quote_extension(room,sid,2,1)
        except (policy.Conflict,frappe.ValidationError):pass
        else:raise AssertionError("Posted invoice allowed incremental mutation")
        return {"classification":"SCOPED_NATIVE_PRE_INVOICE_INCREMENTAL_EXTENSION","base_minor":"1500","additional_minor":"1200","native_invoice_minor":"2700","currency":"USD","manager_only":True,"same_key_replay":"PASS","posted_invoice_immutable":True,"post_invoice_extension":"NOT_ADMITTED","release_authorized":False}
    finally:
        frappe.db.rollback();frappe.set_user(prior)
        for k,v in previous.items():
            if v is sentinel:frappe.conf.pop(k,None)
            else:frappe.conf[k]=v
