"""Untrusted typed read gateway; no model runner or microphone access yet."""
import frappe
from . import api, policy

@frappe.whitelist(methods=["POST"])
def read(raw):
    api._authorize()
    tool=policy.read_intent(raw)
    board=api.room_board()
    return {"tool":tool,"rooms":policy.render_read(tool,board["rooms"]),
            "as_of":board["server_utc"],"classification":"SYNTHETIC",
            "authority":"Frappe room board","mutation":False}


@frappe.whitelist(methods=["POST"])
def interpret(text):
    api._authorize()
    if frappe.conf.get("lifeline_local_model_probe") != 1:
        frappe.throw("Local model qualification disabled")
    from .local_model import select
    import json
    tool=select(text)
    if tool is None: return {"status":"ABSTAIN","mutation":False}
    return read(json.dumps({"tool":tool,"args":{}}))


@frappe.whitelist(methods=["POST"])
def offline_text(text):
    """Limited deterministic fallback; no cloud or model dependency."""
    api._authorize()
    from .offline_intent import select_read
    import json
    tool=select_read(text)
    if tool is None: return {"status":"ABSTAIN","mutation":False,"mode":"OFFLINE_TEXT_ONLY"}
    return {**read(json.dumps({"tool":tool,"args":{}})),"mode":"OFFLINE_TEXT_ONLY"}
