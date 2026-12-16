import re
import frappe
from frappe.model.document import Document

class LifelineRoom(Document):
    def validate(self):
        if not isinstance(self.code,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",self.code):
            frappe.throw("Invalid room code")
        if self.capacity is None or not 1<=self.capacity<=100:
            frappe.throw("Invalid room capacity")
        if self.is_new():
            if self.readiness not in ("READY","MAINTENANCE") or self.active_stay:
                frappe.throw("New room cannot contain an occupancy")
        elif not self.flags.ignore_permissions:
            previous=self.get_doc_before_save()
            if previous and (previous.active_stay!=self.active_stay or previous.readiness!=self.readiness or previous.code!=self.code):
                frappe.throw("Use approved hospitality workflow")
