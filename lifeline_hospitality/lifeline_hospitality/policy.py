"""V4 hospitality business contracts. No persistence, authentication or accounting engine."""
import datetime as dt
import hashlib
import json
import re

class Invalid(ValueError): pass
class Conflict(ValueError): pass

def amount(value, currency):
    """Exact minor units; currency scales and accounting mapping require site approval."""
    if currency not in ("USD","ZWG") or not isinstance(value,str) or not re.fullmatch(r"0|[1-9][0-9]{0,12}",value):
        raise Invalid("invalid monetary input")
    n=int(value)
    if n>10**12: raise Invalid("amount outside candidate limit")
    return n

def stamp(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})",value):
        raise Invalid("explicit offset timestamp required")
    try: return dt.datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(dt.timezone.utc).isoformat().replace("+00:00","Z")
    except (ValueError,OverflowError) as e: raise Invalid("invalid timestamp") from e

def _time(v): return dt.datetime.fromisoformat(stamp(v).replace("Z","+00:00"))
def fingerprint(operation,payload):
    # Derived from the existing Forge canonical payload / replay contract.
    if not isinstance(operation,str) or not isinstance(payload,dict): raise Invalid("invalid command")
    try: b=json.dumps([operation,payload],sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
    except (TypeError,ValueError) as e: raise Invalid("invalid command payload") from e
    return hashlib.sha256(b).hexdigest()

def check_in(room,due_at,now):
    if not isinstance(room,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",room): raise Invalid("invalid room code")
    n,d=stamp(now),stamp(due_at)
    if _time(d)<=_time(n): raise Invalid("deadline must follow check-in")
    return {"room":room,"state":"ACTIVE","revision":1,"started_at":n,"due_at":d}

def _current(stay,revision):
    if type(revision) is not int or stay["state"]!="ACTIVE" or stay["revision"]!=revision:
        raise Conflict("stay revision changed or stay not active")

def extend(stay,revision,due_at,now):
    _current(stay,revision); d=stamp(due_at)
    if _time(d)<=max(_time(now),_time(stay["due_at"])): raise Invalid("extension must increase deadline and end in future")
    return {**stay,"revision":revision+1,"due_at":d}

def checkout(stay,revision,now):
    _current(stay,revision); n=stamp(now)
    if _time(n)<_time(stay["started_at"]): raise Invalid("checkout precedes check-in")
    return {**stay,"state":"CHECKED_OUT","revision":revision+1,"checked_out_at":n}

def alert(stay,now):
    if stay["state"]!="ACTIVE" or _time(now)<_time(stay["due_at"]): return None
    return {"kind":"OVERDUE","revision":stay["revision"],"due_at":stamp(stay["due_at"])}

def print_transition(state,event):
    transitions={("PENDING","DISPATCH"):"DISPATCHING",
                 ("DISPATCHING","DRIVER_ACK"):"DRIVER_ACCEPTED",
                 ("DISPATCHING","INTERRUPTED"):"UNKNOWN",
                 ("DISPATCHING","PROVEN_NOT_SUBMITTED"):"PENDING",
                 ("UNKNOWN","OPERATOR_CONFIRMS"):"PHYSICAL_CONFIRMED",
                 ("DRIVER_ACCEPTED","OPERATOR_CONFIRMS"):"PHYSICAL_CONFIRMED"}
    try: return transitions[(state,event)]
    except KeyError as e: raise Conflict("print transition denied; verify output before issuing marked copy") from e

def require_current_stay(stay,stay_id,revision):
    if not isinstance(stay_id,str) or stay.get("stay_id")!=stay_id:
        raise Conflict("stay identity changed")
    _current(stay,revision)
    return stay
def parse_revision(v):
    if isinstance(v,str) and re.fullmatch(r"[1-9][0-9]{0,9}",v): v=int(v)
    if type(v) is not int or not 1<=v<=2147483646: raise Invalid("invalid revision")
    return v

def native_minor(v):
    """USD/ZWG two-place candidate native boundary, signed for GL readback."""
    from decimal import Decimal, InvalidOperation
    if isinstance(v,bool) or not isinstance(v,(int,float,str,Decimal)): raise Invalid("invalid native monetary value")
    try:
        n=Decimal(str(v))
        if not n.is_finite() or abs(n)>10**10: raise Invalid("native amount outside candidate range")
        # Decimal tuple exponent check via exact quantization, no rounding allowed.
        if n!=n.quantize(Decimal("0.01")): raise Invalid("unexpected native precision")
        return int(n*100)
    except (InvalidOperation,ValueError,OverflowError) as e: raise Invalid("invalid native monetary value") from e

def verify_native_gl(rows,company,debit_account,credit_account,amount_minor):
    """Validate the native no-tax, same-currency fixture postings, not a ledger."""
    if debit_account==credit_account or type(amount_minor) is not int or amount_minor<=0:
        raise Invalid("invalid native GL contract")
    if len(rows)<2: raise Invalid("native GL entries missing")
    debit=credit=0
    for row in rows:
        if row["company"]!=company or row["account_currency"]!="USD": raise Invalid("native GL scope mismatch")
        d,c=native_minor(row["debit"]),native_minor(row["credit"])
        if row["account"]==debit_account and d>0 and c==0: debit+=d
        elif row["account"]==credit_account and c>0 and d==0: credit+=c
        else: raise Invalid("unexpected native GL account or direction")
    if debit!=amount_minor or credit!=amount_minor: raise Invalid("native GL amount mismatch")
    return debit


def receipt_event(record,event,attempt_id):
    """Fence receipt state updates by a fresh attempt ID. Never prove printing by a spool ack."""
    if not isinstance(attempt_id,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",attempt_id):
        raise Invalid("invalid attempt identifier")
    prior=record.get("attempt_id")
    if event=="DISPATCH":
        if prior==attempt_id: raise Conflict("attempt already used")
    elif prior!=attempt_id:
        raise Conflict("stale print attempt")
    return {"state":print_transition(record["state"],event),"attempt_id":attempt_id}

def copy_reason(state,reason):
    if state not in ("UNKNOWN","PHYSICAL_CONFIRMED"):
        raise Conflict("resolve original print before requesting copy")
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240 or any(ord(c)<32 for c in reason.strip()):
        raise Invalid("bounded copy reason required")
    return reason.strip()

def reconcile_shift(opening,counted,posted_amounts,native_cash_delta):
    """Comparison only. All payment facts must be read from native ERPNext."""
    start,end=amount(opening,"USD"),amount(counted,"USD")
    if type(native_cash_delta) is not int or abs(native_cash_delta)>10**12:
        raise Invalid("invalid native cash delta")
    if any(type(n) is not int or not 0<n<=10**12 for n in posted_amounts):
        raise Invalid("invalid payment amount")
    posted=sum(posted_amounts)
    expected=start+posted
    if expected>10**12: raise Invalid("shift total outside candidate limit")
    variance=end-expected; delta=native_cash_delta-posted
    return {"expected_minor":str(expected),"counted_minor":str(end),
            "difference_minor":str(variance),"ledger_difference_minor":str(delta),
            "state":"CLOSED" if variance==0 and delta==0 else "REVIEW_REQUIRED"}

def read_intent(raw):
    """Untrusted local model output: only two parameter-free read tools in this slice."""
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise Invalid("duplicate JSON key")
            d[k]=v
        return d
    if not isinstance(raw,str) or len(raw)>512: raise Invalid("bounded JSON intent required")
    try: obj=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,RecursionError) as e: raise Invalid("invalid intent JSON") from e
    if not isinstance(obj,dict) or set(obj)!={"tool","args"} or obj["args"]!={} or obj["tool"] not in ("rooms.list_available","stays.list_due"):
        raise Invalid("tool not admitted")
    return obj["tool"]

def render_read(tool,rows):
    if tool=="rooms.list_available":
        return [r["room"] for r in rows if r["readiness"]=="READY"]
    if tool=="stays.list_due":
        return [r["room"] for r in rows if r["readiness"]=="OCCUPIED" and r["overdue"] is True]
    raise Invalid("tool not admitted")

def require_settled_checkout(linked,docstatus,outstanding):
    # Native Frappe DocStatus is an int subtype. Preserve exact submitted
    # integer semantics, rejecting booleans, strings and floats.
    if linked is not True or not isinstance(docstatus,int) or isinstance(docstatus,bool) or int.__int__(docstatus)!=1 or native_minor(outstanding)!=0:
        raise Conflict("submitted settled invoice required for checkout")

def require_unbilled_extension(invoice):
    if invoice: raise Conflict("billed extension needs approved tariff and new native charge")


def tender_plan(outstanding_minor, legs):
    """Bounded same-currency native payment request. No provider execution."""
    balance=amount(outstanding_minor,"USD")
    if not isinstance(legs,list) or not 1<=len(legs)<=2: raise Invalid("one or two tender legs required")
    out=[]; seen=set()
    for leg in legs:
        if not isinstance(leg,dict) or set(leg)!={"method","amount_minor"}: raise Invalid("invalid tender fields")
        method=leg["method"]
        if method not in ("CASH","BANK_RECORDED") or method in seen: raise Invalid("unsupported or duplicate tender")
        n=amount(leg["amount_minor"],"USD")
        if n<=0 or n>balance: raise Invalid("tender exceeds remaining amount or is zero")
        balance-=n; seen.add(method); out.append((method,n))
    return out,balance

def verify_remaining(before,posted,after):
    a,b=native_minor(before),native_minor(after)
    if type(posted) is not int or not 0<posted<=a or b!=a-posted:
        raise Conflict("native receivable readback mismatch")
    return b


def transport_admission(state,stored_attempt,attempt,stored_actor,actor,issued_at):
    if state!="DISPATCHING" or not attempt or stored_attempt!=attempt or stored_actor!=actor or issued_at:
        raise Conflict("No fresh actor-bound transport admission; quarantine ambiguous output")


def verify_native_postings(rows, company, expected):
    """Read-back oracle for a bounded native posting; not an accounting engine.

    The independently approved expected vector contains gross debit/credit in
    base and account currencies (two minor digits). This slice admits positive
    directional postings only; signed reversal semantics need native proof.
    """
    if not isinstance(company,str) or not company or not isinstance(expected,list) or not 2<=len(expected)<=100:
        raise Invalid('invalid expected posting vector')
    names=('debit_minor','credit_minor','account_debit_minor','account_credit_minor')
    oracle={}
    for item in expected:
        if not isinstance(item,dict) or set(item)!={'account','account_currency',*names}:
            raise Invalid('invalid expected account fields')
        account,currency=item['account'],item['account_currency']
        if not isinstance(account,str) or not account.strip() or account in oracle or currency not in ('USD','ZWG'):
            raise Invalid('invalid or duplicate expected account')
        values=tuple(amount(item[n],'USD' if i<2 else currency) for i,n in enumerate(names))
        if not any(values) or bool(values[0])!=bool(values[2]) or bool(values[1])!=bool(values[3]):
            raise Invalid('invalid expected debit/credit directions')
        oracle[account]=(currency,values)
    debit=sum(v[1][0] for v in oracle.values()); credit=sum(v[1][1] for v in oracle.values())
    if not 0<debit==credit<=10**12:
        raise Invalid('expected base ledger is not balanced')
    if not isinstance(rows,list) or not 2<=len(rows)<=1000:
        raise Conflict('native posting rows missing or outside qualified scope')
    actual={}
    for row in rows:
        account=row['account']
        if row['company']!=company or account not in oracle or row['account_currency']!=oracle[account][0]:
            raise Conflict('native account or company mismatch')
        values=tuple(native_minor(row[k]) for k in ('debit','credit','debit_in_account_currency','credit_in_account_currency'))
        d,c,ad,ac=values
        if min(values)<0 or not any(values) or (d and c) or (ad and ac) or bool(d)!=bool(ad) or bool(c)!=bool(ac):
            raise Conflict('unexpected native posting direction')
        totals=actual.setdefault(account,[0,0,0,0])
        for i,value in enumerate(values): totals[i]+=value
    if set(actual)!=set(oracle) or any(tuple(actual[k])!=v[1] for k,v in oracle.items()):
        raise Conflict('native posting amount mismatch')
    return {'base_debit_minor':str(debit),'base_credit_minor':str(credit),'accounts':len(oracle)}


def refund_budget(original_minor, prior_refunds, requested_minor, currency):
    """Pure cap check; caller must obtain prior native refunds under lock."""
    original=amount(original_minor,currency); requested=amount(requested_minor,currency)
    if not isinstance(prior_refunds,list) or len(prior_refunds)>1000 or not original or not requested:
        raise Invalid('invalid refund budget')
    prior=[amount(v,currency) for v in prior_refunds]
    if any(v<=0 for v in prior) or sum(prior)+requested>original:
        raise Invalid('refund exceeds original settled amount')
    return str(original-sum(prior)-requested)


def verify_receivable_allocations(rows, company, customer, account, invoice, invoice_minor, payments, outstanding_minor):
    """Exact same-currency synthetic payment-ledger vector, independent of GL."""
    total=amount(invoice_minor,"USD")
    outstanding=amount(outstanding_minor,"USD")
    if total<=0 or not isinstance(payments,list) or not 1<=len(payments)<=10:
        raise Invalid("Invalid receivable fixture oracle")
    expected={("Sales Invoice",invoice):total}
    for payment in payments:
        if not isinstance(payment,dict) or set(payment)!={"payment_id","amount_minor"}:
            raise Invalid("Invalid payment oracle")
        key=("Payment Entry",payment["payment_id"])
        value=amount(payment["amount_minor"],"USD")
        if key in expected or value<=0:raise Invalid("Duplicate or nonpositive payment oracle")
        expected[key]=-value
    if sum(expected.values())!=outstanding:raise Invalid("Inconsistent independent outstanding oracle")
    if not isinstance(rows,list) or len(rows)!=len(expected):raise Conflict("Unexpected active allocation row count")
    actual={}
    for row in rows:
        if (row["company"]!=company or row["party_type"]!="Customer" or row["party"]!=customer
            or row["account"]!=account or row["account_type"]!="Receivable"
            or row["account_currency"]!="USD" or row["against_voucher_type"]!="Sales Invoice"
            or row["against_voucher_no"]!=invoice or row["delinked"]!=0):
            raise Conflict("Native receivable scope or reference differs from oracle")
        key=(row["voucher_type"],row["voucher_no"])
        if key in actual or key not in expected:raise Conflict("Duplicate or unexpected native allocation")
        value=native_minor(row["amount"])
        if native_minor(row["amount_in_account_currency"])!=value:raise Conflict("Unexpected native allocation currency")
        actual[key]=value
    if actual!=expected:raise Conflict("Native payment ledger amount or allocation mismatch")
    return {"invoice_minor":str(total),"outstanding_minor":str(outstanding),"active_allocation_rows":len(actual),"payment_count":len(payments)}


def verify_guest_bound_payment(payment,invoice,stays,company,receivable_account):
    """Validate one submitted USD payment against its unique native guest-bound folio.
    Native permission, site and accounting admission are checked by the caller.
    No global guest assumption and no authority to create or post a document.
    """
    if not all(isinstance(row,dict) for row in (payment,invoice)) or not isinstance(stays,list) or len(stays)!=1 or not isinstance(stays[0],dict):
        raise Conflict("Unique guest-bound stay required")
    stay=stays[0]; guest=stay.get("guest_customer"); name=invoice.get("name")
    if not isinstance(guest,str) or not guest.strip() or not isinstance(name,str) or not name.strip() or not stay.get("name") or stay.get("sales_invoice")!=name or stay.get("state") not in ("ACTIVE","CHECKED_OUT"):
        raise Conflict("Native stay ownership differs")
    if invoice.get("docstatus")!=1 or invoice.get("company")!=company or invoice.get("customer")!=guest or invoice.get("currency")!="USD" or invoice.get("debit_to")!=receivable_account:
        raise Conflict("Native invoice ownership differs")
    expected={"docstatus":1,"payment_type":"Receive","party_type":"Customer","party":guest,"company":company,"paid_from":receivable_account,"paid_from_account_currency":"USD","paid_to_account_currency":"USD"}
    if any(payment.get(k)!=v for k,v in expected.items()):
        raise Conflict("Native payment ownership differs")
    refs=payment.get("references")
    if not isinstance(refs,list) or len(refs)!=1 or not isinstance(refs[0],dict) or refs[0].get("reference_doctype")!="Sales Invoice" or refs[0].get("reference_name")!=name:
        raise Conflict("Native payment requires exactly one linked invoice")
    minor=native_minor(payment.get("received_amount"))
    if minor<=0 or native_minor(payment.get("paid_amount"))!=minor or native_minor(refs[0].get("allocated_amount"))!=minor or native_minor(payment.get("unallocated_amount") or 0)!=0 or native_minor(payment.get("difference_amount") or 0)!=0 or payment.get("deductions")!=[]:
        raise Conflict("Native payment allocation differs")
    return minor
