"""Operator-managed wakeup for native Frappe RQ, disposable site only."""
import time
import frappe
from . import api

def run(seconds=60):
    api._gate()
    if frappe.session.user!="Administrator":
        frappe.throw("Operator console only",frappe.PermissionError)
    if type(seconds) is not int or not 1<=seconds<=3600:
        raise ValueError("Bounded qualification interval required")
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            api._gate()
            # Native job queue; same stable site-scoped job ID. Durable alert rows
            # remain authoritative even if Redis restarts or enqueue is repeated.
            frappe.enqueue("lifeline_hospitality.api.scan_due",queue="short",
                           timeout=15,job_id="lifeline-due-scan",deduplicate=True)
        finally:
            # Do not hold a database snapshot across the next wakeup.
            frappe.db.rollback()
        time.sleep(min(1.0,max(0,end-time.monotonic())))
