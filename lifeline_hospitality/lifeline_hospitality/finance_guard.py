"""Bounded connection-level admission for the synthetic finance transaction.

The framework, not this helper, commits or rolls back. All finance entrypoints
acquire the same lock before cash-account, room, shift or command locks. This
is a scoped serialization candidate; independent native ERPNext writers are
not covered. Connection teardown also releases MariaDB advisory locks.
"""
from . import policy

LOCK_NAME="lifeline-v4.test:synthetic-finance"
WAIT_SECONDS=30


def require_held(db):
    holder,connection=db.sql("SELECT IS_USED_LOCK(%s), CONNECTION_ID()",(LOCK_NAME,))[0]
    if holder is None or holder!=connection:
        raise policy.Conflict("Finance admission lock not owned by current connection")
    return connection


def refresh_clean_snapshot(db):
    """Refresh only a read-only-to-date, callback-free synthetic transaction.

    Frappe's MariaDB adapter also maps CHECKREAD (stale snapshot) to
    QueryDeadlockError. Waiting for a session advisory lock does not refresh
    a prior consistent-read snapshot. Do not change isolation or discard any
    caller writes, callbacks or transaction-control restrictions.
    """
    if getattr(db,"transaction_writes",None)!=0 or getattr(db,"in_read_only_transaction",True) or getattr(db,"_disable_transaction_control",True):
        return False
    hooks=[getattr(db,k,None) for k in ("before_commit","after_commit","before_rollback","after_rollback")]
    if any(h is None or not hasattr(h,"__len__") or len(h)!=0 for h in hooks):
        return False
    if not callable(getattr(db,"rollback",None)):
        return False
    db.rollback()
    if db.transaction_writes!=0:
        raise policy.Conflict("Clean finance snapshot reset not established")
    require_held(db)  # named lock is session-scoped, not transaction-scoped
    return True


def acquire(db,site):
    if site!="lifeline-v4.test":
        raise policy.Conflict("Synthetic finance lock scope required")
    # Fail before acquisition if the real framework lacks lifecycle hooks.
    if not all(callable(getattr(getattr(db,k,None),"add",None)) for k in ("after_commit","after_rollback")):
        raise policy.Conflict("Finance transaction completion hooks unavailable")
    holder,connection=db.sql("SELECT IS_USED_LOCK(%s), CONNECTION_ID()",(LOCK_NAME,))[0]
    # Reentrant native calls inside the same open transaction do not increment
    # MariaDB's named-lock reference count.
    if holder==connection:
        return
    if db.sql("SELECT GET_LOCK(%s,%s)",(LOCK_NAME,WAIT_SECONDS))[0][0]!=1:
        raise policy.Conflict("Finance busy; reconcile and retry the same request")
    def release():
        released=db.sql("SELECT RELEASE_LOCK(%s)",(LOCK_NAME,))[0][0]
        if released!=1:
            raise policy.Conflict("Finance connection lock release not established")
    try:
        refresh_clean_snapshot(db)
        db.after_commit.add(release)
        db.after_rollback.add(release)
        require_held(db)
    except BaseException:
        release()
        raise
