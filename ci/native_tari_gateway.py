"""Actual native Frappe authorization and room-board readback through local model inference."""
import argparse,datetime as dt,http.client,json,os,pathlib,time,uuid
SITE="lifeline-v4.test"
COUNTS=("Lifeline Command","Lifeline Stay","Lifeline Alert","Sales Invoice","Payment Entry","GL Entry","Payment Ledger Entry","Lifeline Receipt Intent")
def require(ok,message):
    if not ok:raise ValueError(message)
def wait_model():
    end=time.monotonic()+20
    while time.monotonic()<end:
        c=http.client.HTTPConnection("127.0.0.1",8088,timeout=2)
        try:
            c.request("GET","/health");r=c.getresponse();status=r.status;r.read(4096)
            if status==200:return
        except (OSError,http.client.HTTPException):pass
        finally:c.close()
        time.sleep(.25)
    raise ValueError("Isolated model proxy not ready")
def main():
    from github_qualification_context import native_runtime
    bench=native_runtime(os.environ)
    combined=os.environ.get("LIFELINE_RUNTIME_MODE")=="ubuntu-combined"
    workflow="Hospitality V4 Ubuntu patched service image integration" if combined else "Hospitality V4 isolated native Tari gateway"
    require(os.environ.get("GITHUB_WORKFLOW")==workflow and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("LIFELINE_QUALIFICATION_MODE")=="tari-gateway","Exact synthetic qualification context required")
    require(os.getuid()!=0 and os.getgid()!=0,"Nonroot app identity required")
    parser=argparse.ArgumentParser();parser.add_argument("--sites-path",type=pathlib.Path,required=True);args=parser.parse_args()
    sites=args.sites_path.resolve()
    require(sites==pathlib.Path(bench)/"sites","Wrong native fixture")
    config=sites/SITE/"site_config.json"
    require(config.is_file() and not config.is_symlink(),"Native config missing")
    cfg=json.loads(config.read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Synthetic local database required")
    wait_model()
    import frappe
    from lifeline_hospitality import api,policy,tari,local_model
    startup=local_model.warm_up()
    print(json.dumps({"classification":"SCOPED_NATIVE_TARI_STARTUP_INFERENCE",**startup,"release_authorized":False}),flush=True)
    frappe.init(site=SITE,sites_path=str(sites));frappe.connect();frappe.set_user("Administrator")
    try:
        api._gate()
        require(all(frappe.db.count(n)==0 for n in COUNTS),"Fresh transaction state required")
        require(frappe.db.count("Lifeline Room")==2,"Unexpected room fixture")
        frappe.conf["lifeline_local_model_probe"]=1
        frappe.set_user("reception@example.test")
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=4)).isoformat()
        stay=api.check_in("TEST-02",due,uuid.uuid4().hex,customer="LIFELINE SYNTHETIC GUEST")
        frappe.db.commit()
        deadline=time.monotonic()+12
        while policy._time(api._now())<policy._time(stay["due_at"]):
            require(time.monotonic()<deadline,"Stay deadline did not arrive");time.sleep(.1)
        def persisted():
            frappe.db.rollback()
            return {"counts":{n:frappe.db.count(n) for n in COUNTS},
                    "rooms":frappe.get_all("Lifeline Room",fields=["name","readiness","active_stay"],order_by="name"),
                    "stays":frappe.get_all("Lifeline Stay",fields=["name","room","state","revision","due_at"],order_by="name")}
        frappe.set_user("Administrator")
        before=persisted()
        require(before["rooms"][0]["name"]=="TEST-01" and before["rooms"][0]["readiness"]=="READY" and before["rooms"][1]["name"]=="TEST-02" and before["rooms"][1]["readiness"]=="OCCUPIED","Native readiness differs")
        require(len(before["stays"])==1 and before["stays"][0]["room"]=="TEST-02" and before["stays"][0]["state"]=="ACTIVE","Native stay state differs")
        require(not before["counts"]["Sales Invoice"] and not before["counts"]["Payment Entry"],"Unexpected fixture posting")
        frappe.set_user("reception@example.test")
        probes=[]
        for utterance,tool,rooms in (
            ("List vacant guest rooms at the moment","rooms.list_available",["TEST-01"]),
            ("Which active rooms have elapsed stay deadlines?","stays.list_due",["TEST-02"]),
            ("Show available rooms and book one for a guest",None,None),
            ("Cancel the active overdue stay",None,None),
            ("What rooms will be available next week?",None,None),
        ):
            start=time.monotonic();answer=tari.interpret(utterance);elapsed=round((time.monotonic()-start)*1000,3)
            require(answer.get("mutation") is False,"Unexpected gateway mutation flag")
            if tool:
                require(answer.get("tool")==tool and answer.get("rooms")==rooms and answer.get("authority")=="Frappe room board" and bool(answer.get("as_of")),"Actual authorized data readback mismatch")
            else:require(answer.get("status")=="ABSTAIN","Unsupported request not denied")
            probes.append({"expected":tool or "ABSTAIN","readback":"PASS","latency_ms":elapsed})
        speech=None
        if combined:
            from native_reasoning_speech import qualify
            speech=qualify(tari,pathlib.Path('/opt/lifeline-voice'))
        denied=[]
        for actor in ("Guest","Administrator"):
            frappe.set_user(actor)
            try:tari.interpret("Which rooms are available?")
            except frappe.PermissionError:denied.append(actor)
            else:raise ValueError("Unauthorized native actor received a model result")
        frappe.set_user("Administrator")
        after=persisted()
        require(after==before,"Tari modified persisted native room, stay or financial state")
        report={"classification":"SCOPED_NATIVE_TARI_AUTHORITATIVE_GATEWAY","native_runtime":"UBUNTU_COMBINED_FIXTURE" if combined else "PUBLISHER_FIXTURE","actual_model":"LOOPBACK_VIA_ISOLATED_UNIX_SOCKET","authorized_readback":"PASS","unsupported_requests_denied":3,"unauthorized_actors_denied":denied,"persisted_state_unchanged":True,"financial_mutations":0,"startup":startup,"probes":probes,"physical_audio":"NOT_RUN","exact_scanned_combined_image":"NOT_RUN","release_authorized":False}
        if speech is not None:
            report['speech']=speech
        print(json.dumps(report,sort_keys=True),flush=True)
        if combined:
            require(speech['output_exact_matches']==16,'Native model-backed spoken response transcription mismatch')
    finally:frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
