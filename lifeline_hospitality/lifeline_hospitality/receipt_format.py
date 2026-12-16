"""Fixed synthetic ESC/POS payload; no arbitrary printer commands."""
import re
from . import policy

def raw_receipt(payment,currency,minor,copy_no,method):
    if not isinstance(payment,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",payment):
        raise policy.Invalid("invalid payment identifier")
    if type(copy_no) is not int or not 0<=copy_no<=9999: raise policy.Invalid("invalid copy")
    if method not in ("CASH","BANK_RECORDED"): raise policy.Invalid("invalid tender")
    n=policy.amount(minor,currency)
    if not n: raise policy.Invalid("nonpositive receipt")
    lines=["LIFELINE SYNTHETIC","COPY "+str(copy_no) if copy_no else "ORIGINAL TEST RECEIPT",
           "NOT A FISCAL RECEIPT","Payment:"]
    lines.extend(payment[i:i+32] for i in range(0,len(payment),32))
    lines.extend([currency+" "+str(n//100)+"."+str(n%100).zfill(2),method])
    if method=="BANK_RECORDED": lines.append("NOT BANK VERIFIED")
    return b"\\x1b@"+("\\n".join(lines)+"\\n\\n\\n").encode("ascii")+b"\\x1dV\\x00"
