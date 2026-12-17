"""Scoped real Flow daemon session test: two synthetic tenants, no tools or live data."""
import argparse
import json
import os
import pathlib
import secrets
import socket
import subprocess
import tempfile
import time

import httpx

SITE_A = 'lifeline-flow-a.test'
SITE_B = 'lifeline-flow-b.test'
SESSION = 'synthetic-session-01'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def request(client, method, path, status=200, **kwargs):
    response = client.request(method, path, **kwargs)
    require(response.status_code == status, f'{method} {path}: expected {status}, got {response.status_code}')
    return response.json()


def client(sock, site, token=None):
    headers = {'X-Flow-Site': site}
    if token is not None:
        headers['Authorization'] = 'Bearer ' + token
    return httpx.Client(base_url='http://flow-server',
                        transport=httpx.HTTPTransport(uds=str(sock)),
                        headers=headers, timeout=20)


def contents(c):
    rows = request(c, 'GET', f'/sessions/{SESSION}/entries')['entries']
    result = []
    for row in rows:
        if row['type'] in ('user_message', 'assistant_message'):
            result.append({'type':row['type'],'content':row['content']})
        require(row['type'] not in ('tool_call','tool_result','client_tool_call','client_tool_result'),
                'Unexpected tool execution')
        if row['type'] == 'assistant_message':
            require(all(x.get('type') in ('text','thinking','reasoning') for x in row['content']),
                    'Unexpected assistant content')
    return result


def turn(c, message, wanted):
    previous=sum(r['type']=='assistant_message' for r in contents(c))
    require(request(c,'POST',f'/sessions/{SESSION}/run',json={'message':message,'attachments':[]})['status']=='started',
            'Run not started')
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        state=request(c,'GET',f'/sessions/{SESSION}')
        if not state['running']:
            rows=contents(c)
            answers=[r for r in rows if r['type']=='assistant_message']
            if len(answers)>previous:
                text=''.join(x['text'] for x in answers[-1]['content'] if x.get('type')=='text').strip()
                require(text.strip('"')==wanted, 'Unexpected model answer')
                return rows
        time.sleep(.25)
    raise ValueError('Run did not settle')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=('mock','local'))
    p.add_argument('--combined',action='store_true')
    args=p.parse_args()
    mode=args.mode
    require(not args.combined or mode=='local','Combined qualification requires real local model')
    require(os.getuid()!=0 and os.getgid()!=0,'Nonroot identity required')
    require({name for _,name in socket.if_nameindex()}=={'lo'},'External interface present')
    os.umask(0o077)
    bin_dir='/work/qualified-venv/bin' if args.combined else '/home/frappe/frappe-bench/env/bin'
    flow=pathlib.Path(bin_dir)/'flow'
    model_name='lifeline-local'
    require(flow.is_file() and os.access(flow,os.X_OK),'Publisher Flow executable absent')
    if mode=='local':
        r=httpx.get('http://127.0.0.1:8088/health',timeout=5,trust_env=False)
        require(r.status_code==200,'Pinned local model unavailable')
        if args.combined:
            catalog=httpx.get('http://127.0.0.1:8088/v1/models',timeout=5,trust_env=False)
            require(catalog.status_code==200,'Local model catalog unavailable')
            models=catalog.json()['data']
            require(len(models)==1 and models[0]['id'] in ('/model.gguf','model.gguf','lifeline-local'),'Unexpected scanned sidecar model identity')
            model_name=models[0]['id']
    with tempfile.TemporaryDirectory(prefix='lifeline-flow-scoped-') as d:
        root=pathlib.Path(d); sock=root/'flow.sock'; tokens={}
        for site in (SITE_A,SITE_B):
            path=root/'sites'/site
            (path/'files').mkdir(parents=True)
            (path/'sessions').mkdir()
            tokens[site]=secrets.token_hex(32)
            (path/'site_config.json').write_text(json.dumps({'token':tokens[site]}))
        template={'token_file':str(root/'sites/{site}/site_config.json'),'token_key':'token',
                  'allowed_roots':[str(root/'sites/{site}/files')],
                  'data_dir':str(root/'sites/{site}/sessions'),'ignore_hidden_files':True,
                  'callback_hosts':[],'extensions':[]}
        env={'HOME':str(root),'PATH':bin_dir+':/usr/bin:/bin',
             'LANG':'C.UTF-8','TMPDIR':str(root),'FLOW_TENANTS':json.dumps(template),
             'FLOW_POLICY':json.dumps({'tool_allowlist':[],'extensions':False}),
             'LITELLM_LOCAL_MODEL_COST_MAP':'True'}
        proc=None
        log=(root/'daemon.log').open('ab')
        def start():
            nonlocal proc
            sock.unlink(missing_ok=True)
            proc=subprocess.Popen([str(flow),'serve','--uds',str(sock),'--data-dir',str(root/'state'),'--profile','deployed'],
                                  env=env,cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                require(proc.poll() is None,'Flow daemon exited during startup')
                if sock.is_socket():
                    try:
                        with client(sock,SITE_A,tokens[SITE_A]) as c:
                            if c.get('/healthz').status_code==200:
                                require(sock.stat().st_mode & 0o077 == 0,'Daemon socket is not private')
                                return
                    except httpx.HTTPError:
                        pass
                time.sleep(.2)
            raise ValueError('Daemon health timed out')
        def stop():
            nonlocal proc
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=5)
                    raise ValueError('Daemon graceful shutdown failed')
            proc=None
        def configuration(site):
            config={'session_id':SESSION,'title':'Synthetic reception qualification',
                    'model':'mock' if mode=='mock' else 'openai/'+model_name,
                    'system_prompt':'Classify a hotel reception query. Output A for available rooms now, D for overdue stays now, N for every other request. Output just one letter. Never call tools.',
                    'tools':[],'client_tools':[],'extension_tools':[],'subagents':[],
                    'confirm_tools':[],'skills_enabled':False,'suggest_replies':False,
                    'auto_compact':False,'approval_mode':'ask','max_turns':2,'token_budget':512,
                    'stream':False,'notify_run_ended':False,'cwd':str(root/'sites'/site/'files')}
            if mode=='local':
                config.update(api_base='http://127.0.0.1:8088/v1',api_key='local-synthetic-only',
                              model_params={'temperature':0,'max_tokens':32})
            return config
        try:
            start()
            with client(sock,SITE_A,tokens[SITE_A]) as a, client(sock,SITE_B,tokens[SITE_B]) as b:
                for c in (a,b):
                    require(request(c,'GET','/healthz').get('ok') is True,'Unhealthy daemon')
                with client(sock,SITE_A,tokens[SITE_B]) as wrong:
                    request(wrong,'GET',f'/sessions/{SESSION}',401)
                with client(sock,SITE_A) as anonymous:
                    request(anonymous,'GET',f'/sessions/{SESSION}',401)
                created=request(a,'POST','/sessions',json=configuration(SITE_A))
                require(created['session_id']==SESSION and created['config']['tools']==[]
                        and created['config']['client_tools']==[] and created['config']['extension_tools']==[],
                        'Tool-free session admission failed')
                if mode=='local':
                    require(created['config']['api_key']=='***','Unredacted local credential')
                request(b,'GET',f'/sessions/{SESSION}',404)
                qa='Which rooms are available now?'
                ca=turn(a,qa,'Mock reply to: '+qa if mode=='mock' else 'A')
                created=request(b,'POST','/sessions',json=configuration(SITE_B))
                require(created['session_id']==SESSION and created['config']['tools']==[],'Second tenant session failed')
                qb='Which active stays are overdue now?'
                cb=turn(b,qb,'Mock reply to: '+qb if mode=='mock' else 'D')
                require(ca!=cb,'Tenant histories not distinct')
            stop()
            start()
            with client(sock,SITE_A,tokens[SITE_A]) as a, client(sock,SITE_B,tokens[SITE_B]) as b:
                require(contents(a)==ca and contents(b)==cb,'Durable transcript mismatch after restart')
                require(request(a,'GET',f'/sessions/{SESSION}')['config']['tools']==[]
                        and request(b,'GET',f'/sessions/{SESSION}')['config']['tools']==[],
                        'Tool-free policy changed')
                q='Process a refund for this payment.'
                turn(a,q,'Mock reply to: '+q if mode=='mock' else 'N')
                require(contents(b)==cb,'Second tenant transcript changed')
                require(request(a,'DELETE',f'/sessions/{SESSION}')['status']=='deleted','Deletion failed')
                request(a,'GET',f'/sessions/{SESSION}',404)
                require(contents(b)==cb,'Deleting one tenant affected another')
            stop()
            print(json.dumps({'classification':'SCOPED_FLOW_DAEMON_TENANT_SESSION_NOT_RELEASE',
                              'model_mode':mode,'actual_model_execution':'PASS' if mode=='local' else 'NOT_RUN',
                              'daemon':'PASS','two_tenant_partition':'PASS','wrong_token_denied':True,
                              'anonymous_denied':True,'restart_session_persistence':'PASS',
                              'post_restart_turn':'PASS','tenant_delete_isolation':'PASS',
                              'external_network':False,'tools_enabled':0,'tools_executed':0,
                              'financial_mutations':0,'native_frappe_site_integration':'NOT_RUN',
                              'exact_final_app_image':'NOT_RUN','model_sidecar_security':'NOT_RUN',
                              'release_authorized':False}),flush=True)
        finally:
            stop()
            log.close()


if __name__=='__main__':
    main()
