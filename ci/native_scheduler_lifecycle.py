"""Native scheduler and RQ worker acceptance on one disposable synthetic site."""
import argparse,datetime as dt,json,os,pathlib,time,uuid
from github_qualification_context import native_runtime
from native_durability import SITE,COMPANY,ACTOR,count

def require(ok,msg):
    if not ok:raise ValueError(msg)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sites-path",type=pathlib.Path,required=True)
    p.add_argument("--phase",choices=("prepare","observe","stopped","restart"),required=True)
    a=p.parse_args()
    mode=os.environ.get("LIFELINE_RUNTIME_MODE","publisher")
    workflows={"publisher":"Hospitality V4 isolated native scheduler lifecycle",
               "ubuntu-combined":"Hospitality V4 Ubuntu patched service image integration"}
    require(mode in workflows and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and
            os.environ.get("GITHUB_WORKFLOW")==workflows[mode],"Exact disposable workflow required")
    require(os.getuid()!=0 and os.getgid()!=0,"Nonroot application identity required")
    require(a.sites_path.resolve()==pathlib.Path(native_runtime(os.environ))/"sites","Unexpected fixture root")
    cfg=json.loads((a.sites_path/SITE/"site_config.json").read_text())
    require(cfg.get("lifeline_synthetic_demo")==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Synthetic local site required")
    import frappe
    from frappe.utils import scheduler,now_datetime
    from lifeline_hospitality import api,policy
    frappe.init(site=SITE,sites_path=str(a.sites_path));frappe.connect();frappe.set_user("Administrator")
    try:
        api._gate()
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Synthetic company required")
        method="lifeline_hospitality.api.scan_due"
        names=frappe.get_all("Scheduled Job Type",filters={"method":method},pluck="name")
        require(len(names)==1,"Native scheduled job absent or ambiguous")
        name=names[0]
        if a.phase=="prepare":
            require(not any(frappe.db.count(x) for x in ("Lifeline Stay","Lifeline Alert","Sales Invoice","Payment Entry")),"Fresh fixture required")
            # Only the existing Lifeline job is admitted in this disposable
            # site. No other scheduled business operation runs during this test.
            frappe.db.set_value("Scheduled Job Type",{"name":["!=",name]},"stopped",1)
            frappe.db.set_value("Scheduled Job Type",name,{"stopped":0,"create_log":1,"last_execution":now_datetime()-dt.timedelta(minutes=2)})
            scheduler.enable_scheduler();frappe.db.commit();frappe.clear_cache()
            require(not scheduler.is_scheduler_inactive(),"Scheduler not enabled")
            require(frappe.get_all("Scheduled Job Type",filters={"stopped":0},pluck="name")==[name],"Unexpected scheduled job")
            frappe.set_user(ACTOR)
            due=policy.stamp((dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=5)).isoformat())
            api.check_in("TEST-01",due,uuid.uuid4().hex,customer="LIFELINE SYNTHETIC GUEST")
            frappe.db.commit()
            time.sleep(max(0,(policy._time(due)-dt.datetime.now(dt.timezone.utc)).total_seconds())+1)
            frappe.db.rollback()
            require(frappe.db.count("Lifeline Alert")==0,"Unexpected alert before worker")
            print(json.dumps({"classification":"SCOPED_SCHEDULER_PREPARE","registered_job":method,"enabled_jobs":1,"release_authorized":False}),flush=True)
        elif a.phase=="observe":
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                frappe.db.rollback()
                alerts=frappe.get_all("Lifeline Alert",fields=["room","kind","revision"])
                logs=frappe.get_all("Scheduled Job Log",filters={"scheduled_job_type":name},pluck="status")
                if len(alerts)==1 and "Complete" in logs:break
                time.sleep(.2)
            require(scheduler.is_schduler_process_running(),"Native scheduler lock not held")
            require(len(alerts)==1 and alerts[0].room=="TEST-01" and alerts[0].kind=="OVERDUE" and alerts[0].revision==1,"Incorrect alert readback")
            require("Complete" in logs and "Failed" not in logs,"Native scheduled job not completed")
            require(not any(frappe.db.count(x) for x in ("Sales Invoice","Payment Entry")),"Unexpected financial mutation")
            print(json.dumps({"classification":"SCOPED_NATIVE_SCHEDULER_EXECUTION","scheduler_lock":"PASS","native_job_log":"Complete","alert_count":1,"financial_mutations":0,"release_authorized":False}),flush=True)
        elif a.phase=="stopped":
            require(not scheduler.is_schduler_process_running(),"Scheduler lock still held")
            require(frappe.db.count("Lifeline Alert")==1,"Persisted alert changed")
            print(json.dumps({"classification":"SCOPED_NATIVE_SCHEDULER_STOP","scheduler_lock_released":True,"persisted_alerts":1,"release_authorized":False}),flush=True)
        else:
            # Require a real second scheduler process and a second native job
            # completion, not just a second direct call to scan_due.
            require(scheduler.is_schduler_process_running(),"Restarted scheduler not running")
            frappe.db.set_value("Scheduled Job Type",name,"last_execution",now_datetime()-dt.timedelta(minutes=2));frappe.db.commit()
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                frappe.db.rollback()
                logs=frappe.get_all("Scheduled Job Log",filters={"scheduled_job_type":name},pluck="status")
                if logs.count("Complete")>=2:break
                time.sleep(.2)
            require(logs.count("Complete")>=2 and "Failed" not in logs,"Native restart did not process scheduled work")
            require(frappe.db.count("Lifeline Alert")==1,"Duplicate or missing durable alert after restart")
            require(not any(frappe.db.count(x) for x in ("Sales Invoice","Payment Entry")),"Unexpected financial mutation")
            print(json.dumps({"classification":"SCOPED_NATIVE_SCHEDULER_RESTART","scheduler_lock":"PASS","completed_jobs":logs.count("Complete"),"duplicate_alerts":0,"financial_mutations":0,"release_authorized":False}),flush=True)
    finally:
        frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
