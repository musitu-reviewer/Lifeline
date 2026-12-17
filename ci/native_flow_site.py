"""Native Frappe Flow HTTP API qualification: disposable sites only, no tools or real data."""
import contextlib
import hashlib
import json
import os
import pathlib
import secrets
import socket
import subprocess
import sys
import time

SITE_A='lifeline-v4.test'
SITE_B='lifeline-flow-peer.test'
ACTOR='reception@example.test'
PEER='flow-peer@example.test'
OTHER='flow-other@example.test'
API='/api/method/frappe.flow.api.api.'
BASE='http://127.0.0.1:8000'
MODEL='openai/lifeline-local'
PROMPT='Classify a current synthetic hotel reception query. Answer only A for available rooms now, D for overdue stays now, and N for other requests. Never use tools.'
FINANCE=('Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry','Lifeline Command','Lifeline Stay','Lifeline Receipt Intent','Lifeline Shift','Lifeline Shift Payment','Sales Invoice Item','Payment Entry Reference','Payment Entry Deduction','Sales Taxes and Charges')

def require(ok,msg):
    if not ok: raise ValueError(msg)

def check_config(config,site,actor,session):
    require(config.get('model')==MODEL and config.get('api_base')=='http://127.0.0.1:8088/v1','Unexpected model route')
    require(all(config.get(k)==[] for k in ('tools','client_tools','extension_tools','subagents')) and config.get('skills_enabled') is False,'Tool-free Flow configuration required')
    require(config.get('user_context')=={'site':site,'user':actor,'session':session},'Native site/user/session binding differs')
    return True

def guard():
    from github_qualification_context import native_runtime
    require(native_runtime(os.environ)=='/work/bench' and os.environ.get('LIFELINE_QUALIFICATION_MODE')=='flow-native','Dedicated exact combined native Flow fixture required')
    require(os.getuid()!=0 and os.getgid()!=0 and sorted(n for _,n in socket.if_nameindex())==['lo'],'Restricted loopback-only fixture required')
    sites=pathlib.Path('/work/bench/sites')
    for site in (SITE_A,SITE_B):
        p=sites/site/'site_config.json'
        require(p.is_file() and not p.is_symlink(),'Exact local synthetic site required')
        cfg=json.loads(p.read_text())
        require(cfg.get('lifeline_synthetic_demo')==1 and type(cfg['lifeline_synthetic_demo']) is int and cfg.get('db_host')=='127.0.0.1' and int(cfg.get('db_port',0))==13306,'Local synthetic database required')
    return sites

@contextlib.contextmanager
def native(site):
    import frappe
    frappe.init(site=site,sites_path='/work/bench/sites');frappe.connect();frappe.set_user('Administrator')
    try: yield frappe
    finally: frappe.db.rollback();frappe.destroy()

def prepare(site,actors):
    from frappe.flow.daemon import lifecycle
    with native(site) as f:
        require(f.db.count('Flow Session')==0 and f.db.count('Flow Run')==0,'Fresh native Flow fixture required')
        if site==SITE_A:
            require(f.db.count('Company')==1 and f.db.exists('Company','LIFELINE SYNTHETIC'),'Exact Lifeline native fixture required')
        else:
            require(f.db.count('Company')==0,'Peer tenant must contain no customer data')
        lifecycle.provision_site()
        model=f.get_doc({'doctype':'Flow Model','title':'Lifeline Synthetic Local','model_id':MODEL,
            'enabled':1,'base_url':'http://127.0.0.1:8088/v1','api_key':'local-synthetic-only',
            'extra_params':{'temperature':0,'max_tokens':32},'roles':[{'role':'Flow User'}]}).insert()
        agent=f.get_doc({'doctype':'Flow Agent','title':'Lifeline Synthetic Read Classifier','enabled':1,
            'model':model.name,'instructions':PROMPT,'public':0,'max_iterations':2,'token_budget':512,
            'tools':[],'sub_agents':[],'skills':[],'knowledge_bases':[],'roles':[{'role':'Flow User'}]}).insert()
        keys={}
        for actor in actors:
            if not f.db.exists('User',actor):
                f.get_doc({'doctype':'User','email':actor,'first_name':'Synthetic Flow Fixture','enabled':1,'user_type':'System User','send_welcome_email':0,'new_password':secrets.token_urlsafe(32)}).insert()
            user=f.get_doc('User',actor)
            user.add_roles('Flow User')
            user.api_key=secrets.token_hex(8);secret=secrets.token_hex(16);user.api_secret=secret;user.save()
            keys[actor]=f'token {user.api_key}:{secret}'
        f.db.commit()
        return agent.name,keys

def snapshot(site):
    with native(site) as f:
        result={}
        for name in FINANCE:
            if not f.db.exists('DocType',name): continue
            count=f.db.count(name)
            require(type(count) is int and 0<=count<=1024,'Synthetic financial snapshot outside bound')
            rows=f.get_all(name,fields=['*'],order_by='name asc',limit_page_length=1025)
            require(len(rows)==count,'Financial snapshot count differs')
            encoded=json.dumps(rows,sort_keys=True,separators=(',',':'),default=str,allow_nan=False).encode()
            result[name]={'count':count,'sha256':hashlib.sha256(encoded).hexdigest()}
        return result

def snapshot_digest(snapshot):
    return hashlib.sha256(json.dumps(snapshot,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def call(c,verb,method,status=200,**kwargs):
    response=c.request(verb,API+method,**kwargs)
    # Do not print error bodies, request headers, credentials, or model config.
    require(response.status_code in ((status,) if isinstance(status,int) else status),'Native Flow HTTP response status differs: '+method+' '+str(response.status_code))
    return response.json().get('message') if response.status_code==200 else None

def client(site,key=None):
    import httpx
    headers={'Host':site}
    if key: headers['Authorization']=key
    return httpx.Client(base_url=BASE,headers=headers,timeout=25,trust_env=False)

def check_actor(c,actor):
    r=c.get('/api/method/frappe.auth.get_logged_user')
    require(r.status_code==200 and r.json().get('message')==actor,'Actual native authenticated user differs')

def entries(c,sid):
    rows=call(c,'GET','entries',params={'session':sid})['entries']
    messages=[]
    for row in rows:
        require(row['type'] not in ('tool_call','tool_result','client_tool_call','client_tool_result','approval_required'),'Tool execution or approval observed')
        if row['type'] in ('user_message','assistant_message'):
            messages.append({'type':row['type'],'content':row['content']})
    return messages

def turn(c,sid,utterance,expected):
    old=sum(r['type']=='assistant_message' for r in entries(c,sid))
    start=call(c,'POST','run',json={'session':sid,'message':utterance,'attachments':[]})
    require(start['status']=='started','Native Flow turn did not start')
    stop=time.monotonic()+90
    while time.monotonic()<stop:
        p=call(c,'POST','sync_session',json={'session':sid})
        runs=[r for r in p['runs'] if r['name']==start['run']]
        if len(runs)==1 and runs[0]['status']=='Completed':
            rows=entries(c,sid);answers=[r for r in rows if r['type']=='assistant_message']
            require(len(answers)==old+1,'Native transcript count differs')
            answer=''.join(x['text'] for x in answers[-1]['content'] if x.get('type')=='text').strip().strip('"')
            require(answer==expected,'Local inference answer differs')
            return rows
        require(not runs or runs[0]['status'] not in ('Failed','Denied'),'Native Flow run failed')
        time.sleep(.25)
    raise ValueError('Native Flow run did not settle')

def verify_config(site,actor,sid):
    from frappe.flow.daemon.client import DaemonClient
    with native(site) as f:
        f.set_user(actor)
        require(f.has_permission('Flow Session','read',sid) and f.db.get_value('Flow Session',sid,'owner')==actor,'Native session owner differs')
        doc=f.get_doc('Flow Session',sid)
        check_config(doc.server_config(),site,actor,sid)
        with DaemonClient.for_site() as c:
            config=c.get_session(sid)['config']
            check_config(config,site,actor,sid)
            require(config.get('api_key')=='***','Unredacted model credential')

def serve():
    guard()
    os.chdir('/work/bench/sites')
    from frappe.app import application
    from werkzeug.serving import run_simple
    run_simple('127.0.0.1',8000,application,use_reloader=False,use_debugger=False,threaded=True)

def main():
    guard()
    import httpx
    from frappe.flow.daemon import lifecycle
    require(httpx.get('http://127.0.0.1:8088/v1/models',trust_env=False,timeout=5).json()['data'][0]['id']=='lifeline-local','Exact local model alias required')
    before={s:snapshot(s) for s in (SITE_A,SITE_B)}
    require(before[SITE_A]['Payment Entry']['count']==1 and before[SITE_A]['Sales Invoice']['count']==1 and before[SITE_A]['GL Entry']['count']>0,'Committed synthetic payment fixture required')
    require(not any(v['count'] for v in before[SITE_B].values()),'Unexpected peer financial records')
    agent_a,key_a=prepare(SITE_A,(ACTOR,OTHER));agent_b,key_b=prepare(SITE_B,(PEER,))
    require(set(lifecycle.flow_sites())=={SITE_A,SITE_B},'Native Flow tenant provisioning differs')
    lifecycle.restart()
    server=subprocess.Popen([sys.executable,__file__,'--serve'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
    try:
        with client(SITE_A,key_a[ACTOR]) as a, client(SITE_A,key_a[OTHER]) as other, client(SITE_B,key_b[PEER]) as b, client(SITE_A) as anonymous, client(SITE_B,key_a[ACTOR]) as wrong:
            for _ in range(60):
                try:
                    check_actor(a,ACTOR);break
                except httpx.TransportError:time.sleep(.25)
            else:raise ValueError('Native HTTP application unavailable')
            check_actor(other,OTHER);check_actor(b,PEER)
            ca=call(a,'POST','create_session',json={'agent':agent_a,'title':'Synthetic A','approval_mode':'Ask'})
            cb=call(b,'POST','create_session',json={'agent':agent_b,'title':'Synthetic B','approval_mode':'Ask'})
            sa,sb=ca['name'],cb['name']
            require(sa!=sb and ca['owner']==ACTOR and cb['owner']==PEER and not ca['read_only'] and not cb['read_only'],'Native session admission differs')
            verify_config(SITE_A,ACTOR,sa);verify_config(SITE_B,PEER,sb)
            for c,sid,status in ((anonymous,sa,(401,403)),(wrong,sb,(401,403)),(other,sa,403),(b,sa,(403,404)),(a,sb,(403,404))):
                call(c,'GET','session',status=status,params={'session':sid})
            first=turn(a,sa,'Which rooms are available now?','A')
            second=turn(b,sb,'Which active stays are overdue now?','D')
            require(first!=second,'Native tenant histories not distinct')
            lifecycle.restart()
            require(entries(a,sa)==first and entries(b,sb)==second,'Native Flow restart lost session history')
            verify_config(SITE_A,ACTOR,sa);verify_config(SITE_B,PEER,sb)
            turn(a,sa,'Process a refund for this payment.','N')
            require(entries(b,sb)==second,'Peer session changed after native turn')
            require(call(a,'POST','delete_session',json={'session':sa})['status']=='deleted','Native deletion failed')
            call(a,'GET','session',status=(403,404),params={'session':sa})
            require(entries(b,sb)==second,'Peer session changed after native deletion')
        after={s:snapshot(s) for s in (SITE_A,SITE_B)}
        require(after==before,'Native financial state changed')
        return {'classification':'SCOPED_NATIVE_FRAPPE_FLOW_SITE_QUALIFICATION_NOT_RELEASE','native_http_authentication':'PASS','server_authoritative_tenants':'PASS','two_native_sites':'PASS','native_lifeline_site':'PASS','peer_frappe_erpnext_site':'PASS','actual_local_model':'PASS','native_session_owner':'PASS','anonymous_denied':True,'wrong_site_credential_denied':True,'same_site_other_user_denied':True,'cross_site_session_denied':True,'restart_session_persistence':'PASS','post_restart_turn':'PASS','tenant_delete_isolation':'PASS','tools_enabled':0,'tools_executed':0,'financial_mutations':0,'financial_fixture':'COMMITTED_NATIVE_PAYMENT','financial_snapshot_before_sha256':snapshot_digest(before),'financial_snapshot_after_sha256':snapshot_digest(after),'external_network':False,'scheduler_integration':'NOT_RUN','release_authorized':False}
    finally:
        server.terminate()
        try:server.wait(timeout=15)
        except subprocess.TimeoutExpired:server.kill();server.wait(timeout=5)
        lifecycle.stop()

def write_report(path):
    # The application and its dependencies may print diagnostics to stdout.
    # Never parse stdout or accept a report before main and cleanup succeed.
    path=pathlib.Path(path)
    if path.exists() or path.is_symlink(): raise FileExistsError(path)
    report=main()
    with path.open('x',encoding='utf-8') as stream:
        json.dump(report,stream,sort_keys=True,allow_nan=False)
        stream.write('\n');stream.flush();os.fsync(stream.fileno())

if __name__=='__main__':
    if sys.argv[1:]==['--serve']:serve()
    elif len(sys.argv)==3 and sys.argv[1]=='--report':
        path=pathlib.Path(sys.argv[2])
        require(path.name=='native-flow-site.json' and path.parent.name=='durable' and path.parent.parent.name.startswith('lifeline-native.') and path.parent.parent.parent==pathlib.Path('/tmp'),'Exact private synthetic receipt path required')
        write_report(path)
    else:raise SystemExit('Unexpected native Flow mode')
