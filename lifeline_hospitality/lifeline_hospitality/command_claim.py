"""Transaction-local unique claim for the app-owned command table.

No commits, rollback, lock retry, accounting SQL or external effects here.
Caller owns the request transaction; a pending record is never a success.
"""
import json
import uuid
from . import policy


def execute(db, cid, operation, phash, actor, action, assert_admitted=None):
    if assert_admitted is not None: assert_admitted()
    marker=json.dumps({"_pending_claim":uuid.uuid4().hex},sort_keys=True)
    lookup="""SELECT command_id,operation,actor,payload_sha256,result_json
        FROM `tabLifeline Command` WHERE name=%s FOR UPDATE"""
    insert="""INSERT INTO `tabLifeline Command`
        (name,command_id,operation,payload_sha256,actor,result_json,owner,modified_by,creation,modified,docstatus,idx)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6),UTC_TIMESTAMP(6),0,0)"""
    values=(cid,cid,operation,phash,actor,marker,actor,actor)
    if assert_admitted is not None:
        # Finance has a separately verified site-scoped connection lock.
        # Use a current read first: a committed replay needs no INSERT or
        # UPDATE, avoiding the duplicate-key upsert's secondary-index locks.
        # A missing row is claimed before action; an unexpected unique-key
        # collision still propagates and rolls back the whole transaction.
        rows=db.sql(lookup,(cid,),as_dict=True)
        assert_admitted()
        if not rows:
            db.sql(insert,values)
            rows=db.sql(lookup,(cid,),as_dict=True)
    else:
        # Operational commands without finance admission retain the atomic
        # unique-key upsert; never overwrite original actor or payload.
        db.sql(insert+" ON DUPLICATE KEY UPDATE name=name",values)
        rows=db.sql(lookup,(cid,),as_dict=True)
    if len(rows)!=1: raise policy.Conflict("Command claim unavailable")
    row=rows[0]
    if (row["command_id"]!=cid or row["operation"]!=operation or
        row["actor"]!=actor or row["payload_sha256"]!=phash):
        raise policy.Conflict("Command identifier conflict")
    raw=row["result_json"]
    if raw!=marker:
        prior=json.loads(raw)
        if not isinstance(prior,dict) or "_pending_claim" in prior:
            raise policy.Conflict("Unresolved command claim; reconcile before retry")
        return prior
    if assert_admitted is not None: assert_admitted()
    result=action()
    if assert_admitted is not None: assert_admitted()
    if not isinstance(result,dict) or "_pending_claim" in result:
        raise policy.Conflict("Invalid command result")
    encoded=json.dumps(result,sort_keys=True,allow_nan=False)
    # Same transaction, same locked row. Only the exact claim may finish.
    db.sql("""UPDATE `tabLifeline Command` SET result_json=%s,
        modified=UTC_TIMESTAMP(6),modified_by=%s
        WHERE name=%s AND actor=%s AND payload_sha256=%s AND result_json=%s""",
        (encoded,actor,cid,actor,phash,marker))
    final=db.sql("""SELECT result_json FROM `tabLifeline Command`
        WHERE name=%s FOR UPDATE""",(cid,),as_dict=True)
    if len(final)!=1 or final[0]["result_json"]!=encoded:
        raise policy.Conflict("Command result not recorded")
    return result
