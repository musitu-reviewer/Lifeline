"""Synthetic-only native ERPNext posting candidate. No alternate ledger.

The exact target transaction behavior has NOT been qualified. Site config
and all fixture accounting data must be explicitly set on a disposable site.
Same-currency partial and two-leg synthetic settlement candidate. No provider verification.
"""
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
import datetime as dt
import frappe
from . import api, policy

SYNTHETIC_PRICE_LIST="LIFELINE SYNTHETIC USD SELLING"

REQUIRED={"company","customer","item","income_account","receivable_account",
          "cash_account","cost_center","cash_mode","rate_minor"}

def _fail(message): frappe.throw(message)

def _config():
    api._gate()
    cfg=frappe.conf.get("lifeline_accounting_fixture")
    if not isinstance(cfg,dict) or set(cfg)!=REQUIRED:
        _fail("Exact synthetic accounting fixture configuration required")
    if cfg["company"]!="LIFELINE SYNTHETIC" or cfg["customer"]!="LIFELINE SYNTHETIC GUEST" or cfg["item"]!="LIFELINE SYNTHETIC STAY":
        _fail("Synthetic fixture identifiers required")
    if any(not isinstance(cfg[k],str) or not cfg[k].strip() for k in REQUIRED):
        _fail("Invalid fixture configuration")
    if policy.amount(cfg["rate_minor"],"USD")<=0: _fail("Fixture amount must be positive")
    if frappe.db.get_value("Company",cfg["company"],"default_currency")!="USD":
        _fail("Only USD fixture company admitted")
    # Native ERPNext v16 requires an explicit selling price-list currency and
    # conversion factor. Only the fixed USD synthetic list is admitted.
    price_list=frappe.db.get_value("Price List",SYNTHETIC_PRICE_LIST,["currency","selling","enabled"],as_dict=True)
    if not price_list or price_list.currency!="USD" or int(price_list.selling or 0)!=1 or int(price_list.enabled or 0)!=1:
        _fail("Native USD synthetic selling price list required")
    if frappe.db.get_value("Item",cfg["item"],"is_stock_item")!=0:
        _fail("Only non-stock accommodation service admitted")
    for k in ("income_account","receivable_account","cash_account"):
        acc=frappe.get_doc("Account",cfg[k]); acc.check_permission("read")
        if acc.company!=cfg["company"] or acc.account_currency!="USD" or acc.is_group:
            _fail("Account must belong to the USD fixture company")
    if frappe.db.get_value("Account",cfg["cash_account"],"account_type")!="Cash":
        _fail("Only native cash account admitted")
    if frappe.db.get_value("Account",cfg["receivable_account"],"account_type")!="Receivable":
        _fail("Only native receivable account admitted")
    return cfg

def _require_stay_customer(stay,cfg):
    if stay.guest_customer!=cfg["customer"]:
        _fail("Stay has no matching native guest binding; reconcile before financial mutation")

def _bank_fixture(cfg):
    """Separate opt-in native synthetic bank account; never a merchant adapter."""
    b=frappe.conf.get("lifeline_bank_fixture")
    if not isinstance(b,dict) or set(b)!={"account","mode"} or any(not isinstance(v,str) or not v for v in b.values()):
        _fail("Exact synthetic bank fixture required")
    if b["account"] in (cfg["cash_account"],cfg["receivable_account"],cfg["income_account"]): _fail("Distinct bank account required")
    acc=frappe.get_doc("Account",b["account"]); acc.check_permission("read")
    if acc.company!=cfg["company"] or acc.account_currency!="USD" or acc.is_group or acc.account_type!="Bank":
        _fail("Native USD bank account required")
    if b["mode"]==cfg["cash_mode"]: _fail("Separate tender mode required")
    return b

def _approved_rate(cfg):
    """Use named native Item Price when provisioned. Fallback is synthetic fixture only."""
    approved=frappe.conf.get("lifeline_approved_item_price")
    if approved is None:
        return {"item_price":None,"amount_minor":cfg["rate_minor"],"currency":"USD","date":_business_day()}
    if not isinstance(approved,dict) or set(approved)!={"name","amount_minor"}:
        _fail("Exact manager-approved synthetic price snapshot required")
    ref=api._key(approved["name"])
    doc=frappe.get_doc("Item Price",ref,for_update=True); doc.check_permission("read")
    from .tariff import snapshot
    quote=snapshot(doc.as_dict(),ref,cfg["item"],_business_day())
    if policy.amount(approved["amount_minor"],"USD")!=policy.amount(quote["amount_minor"],"USD"):
        _fail("Approved tariff amount changed; require new approval")
    return quote

def _billed_rate(stay):
    if not stay.billed_minor: _fail("Missing immutable billed amount; reconcile legacy fixture")
    return policy.amount(stay.billed_minor,"USD")

def _minor(v):
    return policy.native_minor(v)

def _business_day():
    return dt.datetime.now(ZoneInfo("Africa/Harare")).date().isoformat()

def _verify_invoice(inv,cfg,minor):
    if (inv.company!=cfg["company"] or inv.customer!=cfg["customer"] or inv.currency!="USD"
        or inv.debit_to!=cfg["receivable_account"] or inv.is_return or inv.is_pos
        or inv.selling_price_list!=SYNTHETIC_PRICE_LIST or inv.price_list_currency!="USD"
        or Decimal(str(inv.plc_conversion_rate))!=1
        or _minor(inv.grand_total)!=minor or _minor(inv.total_taxes_and_charges or 0)!=0
        or _minor(inv.discount_amount or 0)!=0 or Decimal(str(inv.conversion_rate))!=1
        or _minor(inv.rounding_adjustment or 0)!=0
        or len(inv.items)!=1 or inv.items[0].item_code!=cfg["item"]
        or Decimal(str(inv.items[0].qty))!=1
        or inv.items[0].income_account!=cfg["income_account"]
        or inv.items[0].cost_center!=cfg["cost_center"]
        or _minor(inv.items[0].rate)!=minor):
        _fail("Native invoice differs from qualified fixture contract")

def _gl_balanced(doctype,name,company,debit_account,credit_account,amount):
    # Read-only native accounting evidence; never insert/update GL Entry.
    rows=frappe.db.sql("""SELECT debit,credit,company,account,account_currency FROM `tabGL Entry`
        WHERE voucher_type=%s AND voucher_no=%s AND is_cancelled=0""",
        (doctype,name),as_dict=True)
    return policy.verify_native_gl(rows,company,debit_account,credit_account,amount)

@frappe.whitelist(methods=["GET"])
def folio_summary(room,stay_id,revision):
    """Read only the linked native invoice for the current synthetic stay."""
    api._authorize()
    cfg=_config()
    code=api._key(room); expected=api._key(stay_id); rev=api._revision(revision)
    # Internal hospitality records are accessed under the existing site/role gate,
    # not by caller-selected invoice ID. The native invoice retains its own permissions.
    r=frappe.get_doc("Lifeline Room",code)
    if r.readiness!="OCCUPIED" or r.active_stay!=expected:
        _fail("Stay changed; refresh room board")
    stay=frappe.get_doc("Lifeline Stay",expected)
    policy.require_current_stay({**api._stay(stay),"stay_id":stay.name},expected,rev)
    if stay.room!=code: _fail("Occupancy invariant violation")
    _require_stay_customer(stay,cfg)
    base={"classification":"SYNTHETIC","authority":"ERPNext Sales Invoice","room":code,
          "stay_id":expected,"revision":rev,"currency":"USD","mutation":False}
    if not stay.sales_invoice:
        return {**base,"state":"UNBILLED","invoice_id":None,"billed_minor":None,"outstanding_minor":None}
    inv=frappe.get_doc("Sales Invoice",stay.sales_invoice)
    inv.check_permission("read")
    billed=_billed_rate(stay)
    _verify_invoice(inv,cfg,billed)
    outstanding=_minor(inv.outstanding_amount)
    if inv.docstatus!=1 or not 0<=outstanding<=billed:
        _fail("Native folio requires reconciliation")
    return {**base,"state":"SETTLED" if outstanding==0 else "OUTSTANDING",
            "invoice_id":inv.name,"billed_minor":str(billed),"outstanding_minor":str(outstanding)}

@frappe.whitelist(methods=["POST"])
def create_invoice(room,stay_id,revision,request_id):
    actor=api._authorize()
    from .finance_guard import acquire
    acquire(frappe.db,frappe.local.site)
    cfg=_config(); code=api._key(room)
    expected=api._key(stay_id); rev=api._revision(revision)
    def action():
        r=api._locked_room(code); stay=api._locked_active(r)
        policy.require_current_stay({**api._stay(stay),"stay_id":stay.name},expected,rev)
        _require_stay_customer(stay,cfg)
        if stay.sales_invoice: _fail("Native invoice already linked")
        if stay.tariff_quote_json:
            import json
            quote=json.loads(stay.tariff_quote_json)
            # Stored snapshot was validated at check-in. Do not silently
            # reprice an existing stay when the operator changes configuration.
            if quote.get("currency")!="USD" or policy._time(quote.get("due_at"))!=policy._time(api._api_time(stay.due_at)):
                _fail("Stored tariff snapshot requires reconciliation")
            quote={**quote,"item_price":None}
        else:
            quote=_approved_rate(cfg)
        rate=policy.amount(quote["amount_minor"],"USD")
        inv=frappe.get_doc(dict(doctype="Sales Invoice",company=cfg["company"],
            customer=cfg["customer"],currency="USD",conversion_rate=1,
            selling_price_list=SYNTHETIC_PRICE_LIST,price_list_currency="USD",plc_conversion_rate=1,
            debit_to=cfg["receivable_account"],posting_date=_business_day(),
            due_date=_business_day(),is_pos=0,ignore_pricing_rule=1,
            disable_rounded_total=1,
            items=[dict(item_code=cfg["item"],qty=1,rate=str(Decimal(rate)/100),
                        income_account=cfg["income_account"],cost_center=cfg["cost_center"])]))
        inv.insert()  # native permissions, validations, no privilege elevation
        _verify_invoice(inv,cfg,rate)
        inv.submit()
        _verify_invoice(inv,cfg,rate)
        if inv.docstatus!=1 or _minor(inv.outstanding_amount)!=rate:
            _fail("Unexpected posted receivable")
        if _gl_balanced("Sales Invoice",inv.name,cfg["company"],cfg["receivable_account"],cfg["income_account"],rate)!=rate:
            _fail("Unexpected posted ledger amount")
        stay.sales_invoice=inv.name; stay.billed_minor=str(rate); stay.tariff_ref=quote["item_price"]; stay.save(ignore_permissions=True)
        return {"invoice_id":inv.name,"amount_minor":str(rate),"currency":"USD","classification":"SYNTHETIC"}
    return api._command("INVOICE",request_id,{"room":code,"stay_id":expected,"revision":rev,"fixture":cfg,"approved_price":frappe.conf.get("lifeline_approved_item_price")},actor,action)

def _post_leg(inv, cfg, account, mode, amount, method, reference):
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
    before=inv.outstanding_amount
    pe=get_payment_entry("Sales Invoice",inv.name,party_amount=float(Decimal(amount)/100),
                         bank_account=account,payment_type="Receive",reference_date=_business_day())
    pe.mode_of_payment=mode; pe.posting_date=_business_day()
    if method=="BANK_RECORDED":
        pe.reference_no=reference
        pe.reference_date=_business_day()
    def validate():
        if (pe.company!=cfg["company"] or pe.party!=cfg["customer"] or pe.payment_type!="Receive"
            or pe.paid_from!=cfg["receivable_account"] or pe.paid_to!=account
            or pe.mode_of_payment!=mode
            or pe.paid_from_account_currency!="USD" or pe.paid_to_account_currency!="USD"
            or _minor(pe.paid_amount)!=amount or _minor(pe.received_amount)!=amount
            or _minor(pe.unallocated_amount or 0)!=0 or _minor(pe.difference_amount or 0)!=0
            or pe.deductions or len(pe.references)!=1
            or pe.references[0].reference_doctype!="Sales Invoice"
            or pe.references[0].reference_name!=inv.name
            or _minor(pe.references[0].allocated_amount)!=amount):
            _fail("Native payment differs from fixture contract")
    validate(); pe.insert(); validate(); pe.submit(); validate()
    if pe.docstatus!=1 or _gl_balanced("Payment Entry",pe.name,cfg["company"],account,cfg["receivable_account"],amount)!=amount:
        _fail("Unexpected payment GL")
    after=frappe.get_doc("Sales Invoice",inv.name,for_update=True)
    policy.verify_remaining(before,amount,after.outstanding_amount)
    return pe,after

def _receive(room,stay_id,revision,legs,request_id,shift_id,operation):
    actor=api._authorize()
    from .finance_guard import acquire
    acquire(frappe.db,frappe.local.site)
    cfg=_config(); code=api._key(room)
    expected=api._key(stay_id); rev=api._revision(revision)
    # Validate shape and canonicalize before replay lookup; outstanding is checked under lock.
    plan,_=policy.tender_plan("1000000000000",legs)
    bank=None
    if any(m=="BANK_RECORDED" for m,n in plan):
        api._authorize(api.MANAGERS)
        bank=_bank_fixture(cfg)
    from . import shifts, receipts
    sid=api._key(shift_id)
    # Serialize on the existing cash-account row before the command lookup.
    # This keeps the first-use command and all native effects in one transaction.
    shifts._account_lock(cfg)
    def action():
        shift=shifts.locked_open(sid,actor,cfg)
        r=api._locked_room(code); stay=api._locked_active(r)
        policy.require_current_stay({**api._stay(stay),"stay_id":stay.name},expected,rev)
        _require_stay_customer(stay,cfg)
        if not stay.sales_invoice: _fail("Native invoice required")
        inv=frappe.get_doc("Sales Invoice",stay.sales_invoice,for_update=True)
        inv.check_permission("read")
        _verify_invoice(inv,cfg,_billed_rate(stay))
        if inv.docstatus!=1: _fail("Submitted invoice required")
        actual,remainder=policy.tender_plan(str(_minor(inv.outstanding_amount)),legs)
        results=[]
        for method,minor in actual:
            account,mode=(cfg["cash_account"],cfg["cash_mode"]) if method=="CASH" else (bank["account"],bank["mode"])
            reference="SYNTH-"+policy.fingerprint(operation,{"request":request_id,"method":method})[:32]
            pe,inv=_post_leg(inv,cfg,account,mode,minor,method,reference)
            shifts.link_payment(shift,pe.name)
            receipt=receipts.create_original(pe.name,actor)
            results.append({"payment_id":pe.name,"amount_minor":str(minor),"receipt_intent_id":receipt,"method":method,
                "provider_status":"NOT_VERIFIED" if method=="BANK_RECORDED" else "NOT_APPLICABLE"})
        if _minor(inv.outstanding_amount)!=remainder: _fail("Unexpected final receivable")
        common={"invoice_id":inv.name,"shift_id":sid,"currency":"USD","classification":"SYNTHETIC",
                "fiscal_status":"NOT_FISCAL","remaining_minor":str(remainder)}
        if operation=="RECEIVE_CASH": return {**common,**results[0]}
        return {**common,"payments":results}
    return api._command(operation,request_id,{"room":code,"stay_id":expected,"revision":rev,
                    "legs":legs,"fixture":cfg,"bank":bank,"shift_id":sid},actor,action)

@frappe.whitelist(methods=["POST"])
def receive_cash(room,stay_id,revision,amount_minor,request_id,shift_id):
    return _receive(room,stay_id,revision,[{"method":"CASH","amount_minor":amount_minor}],request_id,shift_id,"RECEIVE_CASH")

@frappe.whitelist(methods=["POST"])
def receive_tenders(room,stay_id,revision,legs,request_id,shift_id):
    # Frappe may serialize arrays as JSON strings.
    if isinstance(legs,str):
        if len(legs)>512: _fail("Tender payload too large")
        import json
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out: _fail("Duplicate tender field")
                out[k]=v
            return out
        legs=json.loads(legs,object_pairs_hook=unique)
    return _receive(room,stay_id,revision,legs,request_id,shift_id,"RECEIVE_TENDERS")
