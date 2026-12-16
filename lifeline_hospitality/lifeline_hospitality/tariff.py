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
