"""Measure committed native Redis/RQ alert delivery on a fresh synthetic site."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import time
import uuid

SITE="lifeline-v4.test"
ROOMS=tuple(f"TEST-{n:02d}" for n in range(1,21))
WAVES=5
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
        for room in ROOMS[2:]:
            frappe.get_doc({"doctype":"Lifeline Room","code":room,"room_label":room,"capacity":2,"readiness":"READY"}).insert()
        frappe.db.commit()
        # No direct scan_due call here. Only the separately started native
        # trigger and RQ worker can create the durable alert records.
        stays={}; all_lag=[]; all_observed=[]; waves=[]
        for revision in range(1,WAVES+1):
            frappe.db.rollback()
            frappe.set_user(ACTOR)
            due=policy.stamp((dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=15)).isoformat())
            for room in ROOMS:
                if revision==1:
                    stays[room]=api.check_in(room,due,uuid.uuid4().hex,customer="LIFELINE SYNTHETIC GUEST")
                else:
                    old=stays[room]
                    stays[room]=api.extend(room,old["stay_id"],old["revision"],due,uuid.uuid4().hex)
                require(stays[room]["revision"]==revision,"Stay revision mismatch")
            frappe.db.commit()
            require(dt.datetime.now(dt.timezone.utc)<policy._time(due),"Fixture writes exceeded deadline window")
            expected={s["stay_id"] for s in stays.values()}
            frappe.set_user("Administrator")
            observed={}
            def read():
                frappe.db.rollback()
                return frappe.db.sql("""SELECT a.stay,a.room,a.revision,
                           TIMESTAMPDIFF(MICROSECOND,a.due_at,a.creation) AS lag_us
                    FROM `tabLifeline Alert` a WHERE a.kind='OVERDUE' AND a.revision=%s
                    ORDER BY a.room""",(revision,),as_dict=True)
            stop=time.monotonic()+25
            while time.monotonic()<stop:
                rows=read()
                require(len(rows)<=len(ROOMS),"Duplicate durable alert")
                for row in rows:
                    require(row.stay in expected and row.revision==revision,"Unexpected occurrence identity")
                    require(int(row.lag_us)>=0,"Premature durable alert")
                    observed.setdefault(row.stay,int((dt.datetime.now(dt.timezone.utc)-policy._time(due)).total_seconds()*1_000_000))
                if len(observed)==len(ROOMS): break
                time.sleep(0.1)
            require(len(observed)==len(ROOMS),"Native queue did not deliver all alerts")
            time.sleep(2)
            rows=read()
            require(len(rows)==len(ROOMS) and {r.stay for r in rows}==expected,"Alert count or identity mismatch")
            require(frappe.db.count("Lifeline Alert")==revision*len(ROOMS),"Unexpected total occurrence count")
            require(frappe.db.count("Lifeline Room",{"readiness":"OCCUPIED"})==len(ROOMS),"Alert changed occupancy")
            lag=[int(r.lag_us) for r in rows]; observed_lag=[observed[r.stay] for r in rows]
            all_lag.extend(lag); all_observed.extend(observed_lag)
            report={"revision":revision,"samples":len(rows),"db_creation_lag_us":lag,"independent_observation_lag_us":observed_lag}
            waves.append(report)
            print(json.dumps({"classification":"SCOPED_NATIVE_RQ_WAVE",**report,"release_authorized":False}),flush=True)
            require(all(0<=x<=SLO_US for x in lag+observed_lag),"Five-second native queue delivery SLO failed")
        require(not frappe.db.count("Sales Invoice") and not frappe.db.count("Payment Entry"),"Unexpected financial mutation")
        evidence={"classification":"SCOPED_NATIVE_RQ_DURABLE_ALERT_DELIVERY","rooms":len(ROOMS),"repetitions":WAVES,"samples":len(all_lag),
                  "waves":waves,"maximum_db_creation_lag_us":max(all_lag),"maximum_independent_observation_lag_us":max(all_observed),
                  "duplicates":0,"occupancy_preserved":True,"financial_mutations":0,
                  "five_second_db_slo":all(0<=x<=SLO_US for x in all_lag),
                  "five_second_observation_slo":all(0<=x<=SLO_US for x in all_observed),
                  "ui_delivery":"NOT_MEASURED","physical_audio":"NOT_MEASURED","release_authorized":False}
        print(json.dumps(evidence,sort_keys=True),flush=True)

    finally:
        frappe.db.rollback();frappe.destroy()

if __name__=="__main__": main()
