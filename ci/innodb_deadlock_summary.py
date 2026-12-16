"""Bounded local synthetic deadlock classification; never echo raw SQL/status."""
import json
import re
import sys

TABLES=("Lifeline Command","Lifeline Room","Lifeline Stay","Lifeline Shift",
        "Lifeline Shift Payment","Lifeline Receipt Intent","Account","Sales Invoice",
        "Payment Entry","GL Entry","Payment Ledger Entry")
MODES={"gap":"locks gap before rec","insert_intention":"insert intention",
       "record_only":"locks rec but not gap","waiting":" waiting",
       "exclusive":"lock_mode x","shared":"lock mode s"}

def summarize(raw):
    text=raw.replace("\\n","\n")
    marker="LATEST DETECTED DEADLOCK"
    if marker not in text:
        return {"classification":"SCOPED_NATIVE_INNODB_DEADLOCK","deadlock_section_present":False,"release_authorized":False}
    block=text.split(marker,1)[1]
    block=re.split(r"\n-+\n(?:TRANSACTIONS|FILE I/O|LOG|BUFFER POOL)",block,maxsplit=1)[0][:262144]
    # Only count lock-description lines, never statements or record payloads.
    lock_lines=[line.lower() for line in block.splitlines() if line.startswith(("RECORD LOCKS","TABLE LOCK"))]
    tables=[name for name in TABLES if any(("tab"+name.lower()+"`") in line for line in lock_lines)]
    counts={k:sum(v in line for line in lock_lines) for k,v in MODES.items()}
    return {"classification":"SCOPED_NATIVE_INNODB_DEADLOCK","deadlock_section_present":True,
            "known_lock_tables":tables,"lock_mode_counts":counts,
            "transactions_described":len(re.findall(r"\*\*\* \([0-9]+\) TRANSACTION:",block)),
            "victim_selected":bool(re.search(r"WE ROLL BACK TRANSACTION",block)),
            "raw_status_preserved":False,"release_authorized":False}

if __name__=="__main__":
    raw=sys.stdin.read(2*1024*1024+1)
    if len(raw)>2*1024*1024: raise ValueError("Oversized private status")
    print(json.dumps(summarize(raw),sort_keys=True))
