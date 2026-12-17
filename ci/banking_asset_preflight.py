"""Sanitize bounded synthetic browser static-asset diagnostics."""
import re

_ASSET = re.compile(r"/assets/erpnext/banking/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:js|css|mjs|woff2?|svg|png)\Z")

def failed_assets(rows):
    if not isinstance(rows,list) or len(rows)>1024:
        raise ValueError("Invalid bounded resource inventory")
    found=set()
    for row in rows:
        if not isinstance(row,dict):
            continue
        path,status=row.get("path"),row.get("status")
        if (isinstance(path,str) and len(path)<=256 and _ASSET.fullmatch(path)
                and type(status) is int and 400<=status<=599):
            found.add((path,status))
    return [{"path":path,"status":status} for path,status in sorted(found)]
