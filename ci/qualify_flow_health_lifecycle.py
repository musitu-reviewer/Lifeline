"""Health-only lifecycle test of real publisher Flow daemon; no site tenants or agent execution."""
import hashlib,json,os,pathlib,signal,stat,subprocess,time
from frappe.flow.daemon import lifecycle
from frappe.flow.daemon.client import DaemonClient
from frappe.utils import get_bench_path
from qualify_flow_runtime_layout import check_layout

def need(ok,msg):
    if not ok:raise ValueError(msg)

def main():
    root=pathlib.Path(get_bench_path())
    uid,gid=os.getuid(),os.getgid()
    need(root==pathlib.Path("/work/bench") and uid!=0 and gid!=0,"Restricted synthetic fixture only")
    need(not list((root/"sites").glob("*/site_config.json")),"No tenants allowed")
    check_layout(root,lifecycle.runtime_dir(),lifecycle.state_dir(),uid)
    need(not lifecycle.healthy(),"Unexpected existing daemon")
    binary=pathlib.Path(lifecycle._flow_bin())
    need(binary.is_file() and os.access(binary,os.X_OK),"Publisher Flow CLI absent")
    sock=lifecycle.socket_path()
    state=lifecycle.state_dir()
    # Test process availability only. No model credentials, tenant tokens,
    # external network, agent sessions, tools or callbacks are admitted.
    env={"HOME":str(state),"PATH":"/usr/local/bin:/usr/bin:/bin","LANG":"C.UTF-8",
         "FLOW_TENANTS":json.dumps(lifecycle.tenant_template()),"FLOW_POLICY":json.dumps({"tool_allowlist":[]})}
    cmd=[str(binary),"serve","--uds",str(sock),"--data-dir",str(state/"data"),"--profile","deployed"]
    marker=state/"lifecycle-synthetic-marker"
    marker.write_bytes(b"synthetic persistent state")
    marker.chmod(0o600)
    events=[]
    def start():
        need(not sock.exists() and not lifecycle.healthy(),"Existing socket")
        p=subprocess.Popen(cmd,cwd=lifecycle.runtime_dir(),env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,umask=0o077,start_new_session=True)
        try:
            deadline=time.monotonic()+30
            while time.monotonic()<deadline and p.poll() is None:
                if lifecycle.healthy():break
                time.sleep(.2)
            need(p.poll() is None and lifecycle.healthy(),"Actual Flow process not ready")
            st=sock.stat()
            need(stat.S_ISSOCK(st.st_mode) and st.st_uid==uid and stat.S_IMODE(st.st_mode)&0o077==0,"Socket not restricted")
            status=pathlib.Path("/proc",str(p.pid),"status").read_text().splitlines()
            need(next(x for x in status if x.startswith("Uid:")).split()[1:]==[str(uid)]*4,"Wrong process user")
            need(next(x for x in status if x.startswith("Gid:")).split()[1:]==[str(gid)]*4,"Wrong process group")
            with DaemonClient(str(sock)) as c:
                response=c.healthz()
            need(isinstance(response,dict),"Invalid health response")
            events.append({"pid":p.pid,"health":"PASS","restricted_identity":True,"socket_mode":oct(stat.S_IMODE(st.st_mode))})
            return p
        except BaseException:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
            raise
    p=None
    try:
        p=start()
        p.terminate()
        rc=p.wait(timeout=15)
        need(rc in (0,-signal.SIGTERM) and not lifecycle.healthy(),"Graceful stop failed")
        events[-1]["shutdown_exit"]=rc
        # Only clean the disposable socket after the child is reaped.
        sock.unlink(missing_ok=True)
        p=start()
        need(marker.read_bytes()==b"synthetic persistent state","State lost across restart")
        p.terminate();rc=p.wait(timeout=15)
        need(rc in (0,-signal.SIGTERM) and not lifecycle.healthy(),"Second shutdown failed")
        events[-1]["shutdown_exit"]=rc
        print(json.dumps({"classification":"SCOPED_FLOW_HEALTH_ONLY_LIFECYCLE","events":events,"persistent_marker":"PASS","network":"none","tenant_count":0,"agent_sessions":0,"tools_enabled":0,"background_jobs":"NOT_RUN","scheduler":"NOT_RUN","tenant_authorization":"NOT_RUN","production_enablement":"NOT_RUN","release_authorized":False}))
    finally:
        if p is not None and p.poll() is None:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
        sock.unlink(missing_ok=True)
        marker.unlink(missing_ok=True)

if __name__=="__main__":main()
