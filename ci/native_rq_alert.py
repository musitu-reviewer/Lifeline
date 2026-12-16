"""Measure committed native Redis/RQ alert delivery on a fresh synthetic site."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import time
import uuid

SITE="lifeline-v4.test"
ROOMS=("TEST-01","TEST-02")
ACTOR="reception@example.test"
SLO_US=5_000_000

def require(condition,message):
    if not condition: raise ValueError(message)

def main():
    from github_qualification_context import validate
    validate(os.environ,"native_erpnext_baseline")
    require(os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 native RQ alert qualification","Exact isolated queue workflow required")
    require(os.getuid()!=0,"Nonroot native application identity required")
    p=argparse.ArgumentParser();p.add_argument("--sites-path",type=Path,required=True);a=p.parse_args()
    require(a.sites_path.resolve()==Path("/home/frappe/frappe-bench/sites"),"Exact disposable bench required")
    cfg=json.loads((a.sites_path/SITE/"site_config.json").read_text())
    require(cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306 and type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1,"Synthetic local fixture required")
    import frappe
    from lifeline_hospitality import api,policy
    frappe.init(site=SITE,sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        api._gate()
        require(not any(frappe.db.count(x) for x in ("Lifeline Stay","Lifeline Alert","Lifeline Command","Sales Invoice","Payment Entry")),"Fresh isolated transaction state required")
        # No direct scan_due call here. Only the separately started native
        # trigger and RQ worker may create the durable alert records.
        frappe.set_user(ACTOR)
        due=policy.stamp((dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=10)).isoformat())
        stays=[api.check_in(room,due,uuid.uuid4().hex,customer="LIFELINE SYNTHETIC GUEST") for room in ROOMS]
        frappe.db.commit()
        expected={s["stay_id"] for s in stays}
        frappe.set_user("Administrator")
        observed={}
        stop=time.monotonic()+30
        while time.monotonic()<stop:
            frappe.db.rollback()
            rows=frappe.db.sql("""SELECT a.stay,a.room,a.revision,
                     TIMESTAMPDIFF(MICROSECOND,s.due_at,a.creation) AS lag_us
                FROM `tabLifeline Alert` a JOIN `tabLifeline Stay` s ON s.name=a.stay
                WHERE a.kind='OVERDUE' ORDER BY a.room""",as_dict=True)
            require(len(rows)<=len(ROOMS),"Duplicate durable alert")
            for row in rows:
                require(row.stay in expected and row.revision==1,"Unexpected occurrence identity")
                require(int(row.lag_us)>=0,"Premature durable alert")
                observed.setdefault(row.stay,int((dt.datetime.now(dt.timezone.utc)-policy._time(due)).total_seconds()*1_000_000))
            if len(observed)==len(ROOMS): break
            time.sleep(0.1)
        require(len(observed)==len(ROOMS),"Native queue did not deliver all alerts")
        # Allow additional trigger cycles and verify the unique committed rows.
        time.sleep(3);frappe.db.rollback()
        rows=frappe.db.sql("""SELECT a.stay,a.room,a.revision,
                 TIMESTAMPDIFF(MICROSECOND,s.due_at,a.creation) AS lag_us
            FROM `tabLifeline Alert` a JOIN `tabLifeline Stay` s ON s.name=a.stay
            WHERE a.kind='OVERDUE' ORDER BY a.room""",as_dict=True)
        require(len(rows)==len(ROOMS) and {r.stay for r in rows}==expected,"Alert count or identity mismatch")
        lag=[int(r.lag_us) for r in rows]
        require(frappe.db.count("Lifeline Room",{"readiness":"OCCUPIED"})==len(ROOMS),"Alert changed occupancy")
        require(not frappe.db.count("Sales Invoice") and not frappe.db.count("Payment Entry"),"Unexpected financial mutation")
        evidence={"classification":"SCOPED_NATIVE_RQ_DURABLE_ALERT_DELIVERY","samples":len(rows),
                  "db_creation_lag_us":lag,"independent_observation_lag_us":[observed[r.stay] for r in rows],
                  "duplicates":0,"occupancy_preserved":True,"financial_mutations":0,
                  "five_second_db_slo":all(0<=x<=SLO_US for x in lag),
                  "five_second_observation_slo":all(0<=x<=SLO_US for x in observed.values()),
                  "ui_delivery":"NOT_MEASURED","physical_audio":"NOT_MEASURED","release_authorized":False}
        print(json.dumps(evidence,sort_keys=True),flush=True)
        require(evidence["five_second_db_slo"] and evidence["five_second_observation_slo"],"Five-second native queue delivery SLO failed")
    finally:
        frappe.db.rollback();frappe.destroy()

if __name__=="__main__": main()
