"""Native Item Price snapshot validation. Configuration approval is external."""
from datetime import date
from . import policy
def snapshot(row,approved_id,item,day):
    if (not isinstance(row,dict) or row.get("name")!=approved_id or row.get("item_code")!=item
        or row.get("currency")!="USD" or row.get("selling")!=1 or row.get("buying")!=0):
        raise policy.Invalid("unapproved native selling price")
    try:
        now=date.fromisoformat(day)
        start=date.fromisoformat(str(row["valid_from"])) if row.get("valid_from") else None
        end=date.fromisoformat(str(row["valid_upto"])) if row.get("valid_upto") else None
    except (TypeError,ValueError) as e: raise policy.Invalid("invalid tariff validity") from e
    if (start and now<start) or (end and now>end) or (start and end and start>end):
        raise policy.Invalid("price outside approved period")
    n=policy.native_minor(row["price_list_rate"])
    if n<=0: raise policy.Invalid("invalid tariff amount")
    return {"item_price":approved_id,"item":item,"currency":"USD","amount_minor":str(n),"date":day}


# Explicit site-approved synthetic duration configuration. No default rates,
# no unapproved currency conversion, and no automatic extension/charge.
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re

def duration_quote(config, mode, hours, start_at):
    required={"version","currency","hourly_minor","overnight_minor","max_hourly_hours",
              "overnight_start","overnight_checkout","grace_minutes"}
    if not isinstance(config,dict) or set(config)!=required:
        raise policy.Invalid("Exact approved duration tariff required")
    version=config["version"]
    if not isinstance(version,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",version) or config["currency"]!="USD":
        raise policy.Invalid("Unapproved duration tariff")
    hourly=policy.amount(config["hourly_minor"],"USD")
    overnight=policy.amount(config["overnight_minor"],"USD")
    maximum=config["max_hourly_hours"]; grace=config["grace_minutes"]
    if not hourly or not overnight or type(maximum) is not int or not 1<=maximum<=48 or type(grace) is not int or not 0<=grace<=120:
        raise policy.Invalid("Invalid approved duration rates or limits")
    def clock(value):
        if not isinstance(value,str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",value):
            raise policy.Invalid("Invalid local tariff time")
        return datetime.strptime(value,"%H:%M").time()
    earliest=clock(config["overnight_start"]); checkout=clock(config["overnight_checkout"])
    if checkout>=earliest:
        raise policy.Invalid("Overnight checkout must be on the next local day")
    start=policy._time(start_at)
    if mode=="HOURLY":
        if isinstance(hours,str) and re.fullmatch(r"[1-9][0-9]?",hours): hours=int(hours)
        if type(hours) is not int or not 1<=hours<=maximum:
            raise policy.Invalid("Whole approved hours required")
        due=start+timedelta(hours=hours); total=hourly*hours
    elif mode=="OVERNIGHT":
        if hours is not None: raise policy.Invalid("Overnight uses approved checkout, not hours")
        local=start.astimezone(ZoneInfo("Africa/Harare"))
        if local.time()<earliest: raise policy.Invalid("Outside approved overnight check-in window")
        due=datetime.combine(local.date()+timedelta(days=1),checkout,tzinfo=local.tzinfo)
        total=overnight
    else:
        raise policy.Invalid("Unknown tariff mode")
    policy.amount(str(total),"USD")
    result={"version":version,"mode":mode,"hours":hours,"currency":"USD","amount_minor":str(total),
            "start_at":policy.stamp(start.isoformat()),"due_at":policy.stamp(due.isoformat()),
            "grace_until":policy.stamp((due+timedelta(minutes=grace)).isoformat()),
            "expires_at":policy.stamp((start+timedelta(seconds=120)).isoformat())}
    result["quote_id"]=policy.fingerprint("DURATION_QUOTE",result)
    return result

def validate_duration_quote(config, quote, now):
    if not isinstance(quote,dict) or not {"mode","hours","start_at"}<=set(quote):
        raise policy.Invalid("Explicit quote required")
    expected=duration_quote(config,quote["mode"],quote["hours"],quote["start_at"])
    if quote!=expected:
        raise policy.Conflict("Tariff quote changed")
    current=policy._time(now)
    if not policy._time(expected["start_at"])<=current<policy._time(expected["expires_at"]) or current>=policy._time(expected["due_at"]):
        raise policy.Conflict("Tariff quote expired")
    return expected


def extension_quote(config, base, revision, hours, quoted_at):
    """Preview one explicitly approved incremental extension of a stored base quote.

    This is a pure pricing policy, not an authorization to mutate an occupied
    room or issue an invoice. The native caller must bind the actual stay,
    check its revision and billing status, and supply site-approved terms.
    """
    if isinstance(base,dict) and "extension_quote" in base:
        raise policy.Conflict("Repeated priced extension not admitted")
    base_fields={"version","mode","hours","currency","amount_minor","start_at",
                 "due_at","grace_until","expires_at","quote_id"}
    if not isinstance(base,dict) or set(base)!=base_fields:
        raise policy.Invalid("Exact stored base tariff required")
    if base["currency"]!="USD" or base["mode"] not in ("HOURLY","OVERNIGHT"):
        raise policy.Invalid("Unapproved base tariff")
    payload={k:v for k,v in base.items() if k!="quote_id"}
    if base["quote_id"]!=policy.fingerprint("DURATION_QUOTE",payload):
        raise policy.Conflict("Stored base tariff changed")
    if not isinstance(config,dict) or set(config)!={"version","currency","hourly_minor","max_additional_hours"}:
        raise policy.Invalid("Exact approved extension terms required")
    version=config["version"]
    if not isinstance(version,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",version) or config["currency"]!="USD":
        raise policy.Invalid("Unapproved extension terms")
    rate=policy.amount(config["hourly_minor"],"USD")
    max_hours=config["max_additional_hours"]
    if rate<=0 or type(max_hours) is not int or not 1<=max_hours<=48:
        raise policy.Invalid("Invalid extension limits")
    if type(hours) is not int or not 1<=hours<=max_hours:
        raise policy.Invalid("Whole approved extension hours required")
    rev=policy.parse_revision(revision)
    start=policy._time(base["start_at"])
    due=policy._time(base["due_at"])
    grace=policy._time(base["grace_until"])-due
    now=policy._time(quoted_at)
    if due<=start or not timedelta(0)<=grace<=timedelta(minutes=120):
        raise policy.Invalid("Invalid stored duration")
    if not start<=now<due:
        raise policy.Conflict("Extension requires an active unexpired stay")
    amount=policy.amount(base["amount_minor"],"USD")
    if amount<=0: raise policy.Invalid("Invalid stored amount")
    extra=rate*hours;total=amount+extra
    policy.amount(str(extra),"USD");policy.amount(str(total),"USD")
    extended=due+timedelta(hours=hours)
    quote={"version":version,"base_quote_id":base["quote_id"],"revision":rev,
           "currency":"USD","hours":hours,"additional_minor":str(extra),
           "total_minor":str(total),"quoted_at":policy.stamp(now.isoformat()),
           "due_at":policy.stamp(extended.isoformat()),
           "grace_until":policy.stamp((extended+grace).isoformat()),
           "expires_at":policy.stamp(min(now+timedelta(seconds=120),due).isoformat())}
    quote["quote_id"]=policy.fingerprint("INCREMENTAL_EXTENSION_QUOTE",quote)
    return quote

def apply_extension(config,base,revision,quote,now):
    """Validate exact approved preview; retain the original base snapshot."""
    import copy
    if not isinstance(quote,dict) or not {"hours","quoted_at"}<=set(quote):
        raise policy.Invalid("Explicit extension quote required")
    expected=extension_quote(config,base,revision,quote["hours"],quote["quoted_at"])
    if quote!=expected:
        raise policy.Conflict("Extension quote or revision changed")
    current=policy._time(now)
    if not policy._time(expected["quoted_at"])<=current<policy._time(expected["expires_at"]):
        raise policy.Conflict("Extension quote expired")
    return {**copy.deepcopy(base),"base_quote":copy.deepcopy(base),
            "extension_quote":copy.deepcopy(expected),"amount_minor":expected["total_minor"],
            "due_at":expected["due_at"],"grace_until":expected["grace_until"]}
