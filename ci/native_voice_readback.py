"""Native synthetic transcript replay with local TTS. Never accepts live audio or sites."""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import socket
import time
import uuid

SITE = 'lifeline-v4.test'
COUNTS = ('Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry',
          'Lifeline Stay','Lifeline Command','Lifeline Receipt Intent',
          'Lifeline Shift','Lifeline Shift Payment','Lifeline Alert')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def normalize(text):
    return ' '.join(re.findall(r'[a-z0-9]+', text.lower()))


def main():
    env = os.environ
    isolated=env.get('GITHUB_WORKFLOW')=='Hospitality V4 isolated native synthetic speech'
    expected = {'CI':'true','GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'musitu-reviewer/Lifeline',
                'GITHUB_REPOSITORY_ID':'1498891738','GITHUB_REF':'refs/heads/qualification/tari-voice-read-admission-20261217',
                'GITHUB_WORKFLOW':'Hospitality V4 scoped native voice transcript readback',
                'GITHUB_JOB':'native_voice_readback','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_EVENT_NAME':'push'}
    if isolated:
        expected.update(GITHUB_WORKFLOW='Hospitality V4 isolated native synthetic speech',GITHUB_REF='refs/heads/qualification/phase1-isolated-native-speech-20261217')
    require(all(env.get(k)==v for k,v in expected.items()), 'Dedicated synthetic workflow required')
    interfaces=sorted(name for _,name in socket.if_nameindex())
    require(not isolated or interfaces==['lo'],'Loopback-only native speech namespace required')
    require(os.getuid()!=0 and os.getgid()!=0, 'Restricted app identity required')
    p = argparse.ArgumentParser()
    p.add_argument('--sites-path', type=pathlib.Path, required=True)
    p.add_argument('--report', type=pathlib.Path, required=True)
    p.add_argument('--asr-root', type=pathlib.Path)
    a = p.parse_args()
    sites = a.sites_path.resolve()
    require(sites==pathlib.Path('/home/frappe/frappe-bench/sites'), 'Unexpected site root')
    cfg_path=sites/SITE/'site_config.json'
    require(cfg_path.is_file() and not cfg_path.is_symlink(), 'Missing exact synthetic config')
    cfg=json.loads(cfg_path.read_text())
    require(type(cfg.get('lifeline_synthetic_demo')) is int and cfg['lifeline_synthetic_demo']==1
            and cfg.get('db_host')=='127.0.0.1' and int(cfg.get('db_port',0))==13306,
            'Disposable local database required')
    report=json.loads(a.report.read_text())
    require(report.get('classification')=='SCOPED_ISOLATED_SYNTHETIC_WHISPER_DIAGNOSTIC_NOT_RELEASE'
            and report.get('synthetic_pass') is True and report.get('exact_matches')==report.get('total')==16
            and report.get('network_interfaces')==['lo'] and report.get('nonroot') is True
            and report.get('silence_pass') is True, 'Exact qualified speech evidence required')
    oracle={'which rooms are available now':('rooms.list_available',['TEST-01']),
            'which stays are overdue':('stays.list_due',['TEST-02']),
            'show the guest folio':None,'do not process a payment':None,
            'the reservation has been cancelled':None,'please show the outstanding balance':None,
            'do not check out this guest':None,'the receptionist needs a receipt':None}
    from voice_output import synthesize
    fresh=None
    if a.asr_root is not None:
        from voice_input import run_corpus
        fresh=run_corpus(a.asr_root)
        if isolated:
            fresh['external_network_isolation']='PASS_LOOPBACK_ONLY'
        require(fresh['exact_matches']==16,'Fresh ASR corpus incomplete')
        require({(r['voice'],normalize(r['expected']),normalize(r['actual'])) for r in fresh['records']}=={(r['voice'],normalize(r['expected']),normalize(r['actual'])) for r in report['records']},'Fresh and qualified corpus differ')
        report={**report,'records':fresh['records'],'silence_text':fresh['silence_text']}
    import frappe
    from lifeline_hospitality import api,policy,tari
    frappe.init(site=SITE,sites_path=str(sites));frappe.connect();frappe.set_user('Administrator')
    try:
        api._gate()
        require(frappe.db.count('Company')==1 and frappe.db.exists('Company','LIFELINE SYNTHETIC')
                and all(frappe.db.count(n)==0 for n in COUNTS)
                and frappe.db.count('Lifeline Room')==2,'Fresh native synthetic fixture required')
        frappe.set_user('reception@example.test')
        due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=4)).isoformat()
        stay=api.check_in('TEST-02',due,uuid.uuid4().hex,customer='LIFELINE SYNTHETIC GUEST')
        frappe.db.commit()
        deadline=time.monotonic()+15
        while policy._time(api._now())<policy._time(stay['due_at']):
            require(time.monotonic()<deadline,'Fixture deadline did not arrive')
            time.sleep(.1)
        def persisted():
            frappe.set_user('Administrator')
            frappe.db.rollback()
            return {'counts':{n:frappe.db.count(n) for n in COUNTS},
                    'rooms':frappe.get_all('Lifeline Room',fields=['name','readiness','active_stay'],order_by='name'),
                    'stays':frappe.get_all('Lifeline Stay',fields=['name','room','state','revision','due_at'],order_by='name')}
        before=persisted()
        require(not any(before['counts'][n] for n in ('Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry')),
                'Unexpected preexisting financial state')
        frappe.set_user('reception@example.test')
        seen=set(); admitted=abstained=0; output=[]
        for row in report['records']:
            phrase=normalize(row['expected']); key=(row['voice'],phrase)
            require(row['voice'] in ('en','en-us') and phrase in oracle and key not in seen
                    and row['exact_match'] is True and normalize(row['actual'])==phrase,'Unexpected corpus')
            seen.add(key)
            result=tari.offline_text(row['actual'])
            require(result.get('mutation') is False and result.get('mode')=='OFFLINE_TEXT_ONLY','Read-only mode required')
            if oracle[phrase] is None:
                require(result.get('status')=='ABSTAIN','Unsupported transcript not denied');abstained+=1
            else:
                tool,rooms=oracle[phrase]
                require(result.get('tool')==tool and result.get('rooms')==rooms
                        and result.get('authority')=='Frappe room board' and bool(result.get('as_of')),
                        'Native authorized room readback mismatch');admitted+=1
            spoken=synthesize(result, a.asr_root)
            expected_text='I cannot answer that request.' if oracle[phrase] is None else {
                'rooms.list_available':'Room test zero one is available.',
                'stays.list_due':'The stay in room test zero two is past the scheduled end time.'
            }[oracle[phrase][0]]
            require(spoken['text']==expected_text,'Speech readback differs from authoritative result')
            output.append({'voice':row['voice'],'input_phrase':phrase,**spoken})
        require(len(seen)==16 and admitted==4 and abstained==12 and len(output)==16,'Incomplete corpus')
        require(report['silence_text'].strip() in ('','[BLANK_AUDIO]') and
                tari.offline_text(report['silence_text']).get('status')=='ABSTAIN','Silence not denied')
        denied=[]
        for actor in ('Guest','Administrator'):
            frappe.set_user(actor)
            try:
                tari.offline_text('Which rooms are available now?')
            except frappe.PermissionError:
                denied.append(actor)
            else:
                raise ValueError('Unauthorized read admitted')
        require(persisted()==before,'Persisted native room/stay/financial state changed')
        output_matches=sum(r.get('output_exact_match') is True for r in output)
        output_pass=fresh is not None and output_matches==16
        print(json.dumps({'classification':'SCOPED_NATIVE_SYNTHETIC_VOICE_TRANSCRIPT_READBACK_NOT_RELEASE',
                          'read_admissions':admitted,'unsupported_abstentions':abstained,'silence_abstention':True,
                          'unauthorized_actors_denied':denied,'persisted_state_unchanged':True,'financial_mutations':0,
                          'actual_speech_archive':17100605555,'publisher_fixture_only':True,'live_microphone':'NOT_RUN',
                          'speech_output':'PASS_SCOPED_NATIVE_TTS','spoken_readbacks':output,'live_asr_in_fixture':'PASS_SCOPED_SYNTHETIC' if fresh else 'NOT_RUN',
                          'fresh_asr_evidence':fresh,
                          'output_transcription':('PASS' if output_pass else 'FAIL') if fresh else 'NOT_RUN','output_exact_matches':output_matches,'network_isolation':'PASS_LOOPBACK_ONLY' if isolated else 'NOT_ESTABLISHED_FOR_PUBLISHER_FIXTURE','network_interfaces':interfaces,
                          'voice_engine_in_same_image':'NOT_RUN','physical_audio':'NOT_RUN','release_authorized':False}),flush=True)
        require(fresh is None or output_pass,'Actual spoken response transcription mismatch')
    finally:
        frappe.db.rollback();frappe.destroy()


if __name__=='__main__':
    main()
