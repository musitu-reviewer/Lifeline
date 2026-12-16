"""Cold-worker catch-up on an isolated synthetic site. No direct due scans."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import time
import uuid

SITE="lifeline-v4.test"
ROOMS=tuple(f"TEST-{i:02d}" for i in range(1,21))
ACTOR="reception@example.test"

def require(condition,message):
    if not condition: raise ValueError(message)

def main():
    from github_qualification_context import validate
    validate(os.environ,"native_erpnext_baseline")
    require(os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 native RQ alert qualification","Exact synthetic workflow required")
    require(os.getuid()!=0,"Nonroot native identity required")
    parser=argparse.ArgumentParser()
    parser.add_argument("--sites-path",type=Path,required=True)
    parser.add_argument("--phase",choices=("prepare","observe"),required=True)
    parser.add_argument("--trigger-start-ns",type=int)
    a=parser.parse_args()
    require(a.sites_path.resolve()==Path("/home/frappe/frappe-bench/sites"),"Exact disposable bench required")
    cfg=json.loads((a.sites_path/SITE/"site_config.json").read_text())
    require(cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306 and type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1,"Synthetic local site required")
    import frappe
    from lifeline_hospitality import api,policy
    frappe.init(site=SITE,sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        api._gate()
        if a.phase=="prepare":
            require(not a.trigger_start_ns,"Unexpected trigger timestamp")
            require(not any(frappe.db.count(x) for x in ("Lifeline Stay","Lifeline Alert","Lifeline Command","Sales Invoice","Payment Entry")),"Fresh fixture required")
            for room in ROOMS[2:]:
                frappe.get_doc({"doctype":"Lifeline Room","code":room,"room_label":room,"capacity":2,"readiness":"READY"}).insert()
            frappe.db.commit()
            frappe.set_user(ACTOR)
            due=policy.stamp((dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=8)).isoformat())
            for room in ROOMS:
                api.check_in(room,due,uuid.uuid4().hex,customer="LIFELINE SYNTHETIC GUEST")
            frappe.db.commit()
            require(dt.datetime.now(dt.timezone.utc)<policy._time(due),"Fixture writes exceeded deadline")
            time.sleep(max(0,(policy._time(due)-dt.datetime.now(dt.timezone.utc)).total_seconds())+2)
            frappe.db.rollback()
            require(frappe.db.count("Lifeline Stay",{"state":"ACTIVE"})==20,"Missing durable stays")
            require(frappe.db.count("Lifeline Alert")==0,"Unexpected worker activity before startup")
            print(json.dumps({"classification":"SCOPED_COLD_WORKER_PREPARED","overdue_stays":20,"alerts_before_worker":0,"release_authorized":False}),flush=True)
            return
        require(a.trigger_start_ns is not None and 0<=time.time_ns()-a.trigger_start_ns<30_000_000_000,"Invalid trigger startup reference")
        stays=frappe.get_all("Lifeline Stay",filters={"state":"ACTIVE"},fields=["name","room","revision","due_at"])
        require(len(stays)==20 and {s.room for s in stays}==set(ROOMS),"Unexpected durable stay set")
        require(all(s.revision==1 and policy._time(api._api_time(s.due_at))<dt.datetime.now(dt.timezone.utc) for s in stays),"Expected expired current revisions")
        expected={(s.name,s.room,s.revision) for s in stays}
        observed={}
        limit=time.monotonic()+10
        def read():
            frappe.db.rollback()
            return frappe.db.sql("""SELECT stay,room,revision,kind FROM `tabLifeline Alert` ORDER BY room""",as_dict=True)
        while time.monotonic()<limit:
            rows=read()
            require(len(rows)<=20 and all((r.stay,r.room,r.revision) in expected and r.kind=="OVERDUE" for r in rows),"Unexpected or duplicate alert")
            now=time.time_ns()
            for row in rows: observed.setdefault(row.stay,(now-a.trigger_start_ns)//1000)
            if len(observed)==20:break
            time.sleep(.1)
        require(len(observed)==20,"Cold worker did not recover all due records")
        time.sleep(3)
        rows=read()
        require(len(rows)==20 and {(r.stay,r.room,r.revision) for r in rows}==expected,"Duplicate or missing committed occurrence")
        require(frappe.db.count("Lifeline Room",{"readiness":"OCCUPIED"})==20,"Occupancy changed")
        require(not frappe.db.count("Sales Invoice") and not frappe.db.count("Payment Entry"),"Unexpected financial mutation")
        max_lag=max(observed.values())
        report={"classification":"SCOPED_NATIVE_COLD_WORKER_CATCHUP","samples":20,"maximum_observed_from_trigger_start_us":max_lag,"all_lag_us":sorted(observed.values()),"five_second_catchup":all(0<=v<=5_000_000 for v in observed.values()),"duplicate_occurrences":0,"occupancy_preserved":True,"financial_mutations":0,"redis_restart":"NOT_RUN","worker_crash":"NOT_RUN","ui_delivery":"NOT_MEASURED","physical_audio":"NOT_MEASURED","release_authorized":False}
        print(json.dumps(report,sort_keys=True),flush=True)
        require(report["five_second_catchup"],"Five-second cold-worker catch-up failed")
    finally:
        frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
