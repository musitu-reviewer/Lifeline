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
