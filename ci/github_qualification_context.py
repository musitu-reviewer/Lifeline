"""Verify the genuine GitHub execution context for synthetic qualification only."""
import json
import os
import re
import sys

REPOSITORY = 'musitu-reviewer/Lifeline'
BRANCH = 'refs/heads/integration/hospitality-v4-github-20261216'
JOBS = frozenset(('source_snapshot','unit_testing','ubuntu_p0_dual_scan','native_image_provenance','native_erpnext_baseline','financial_pdf_extraction_regression','client_pending_request_regression','scoped_candidate_evidence','exact_python_install'))


def validate(env, expected_job):
    required = {'CI':'true','GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':REPOSITORY,
                'GITHUB_REF':BRANCH,'RUNNER_ENVIRONMENT':'github-hosted','GITHUB_JOB':expected_job}
    if expected_job not in JOBS or any(env.get(k)!=v for k,v in required.items()):
        raise ValueError('Unexpected GitHub qualification context')
    if env.get('GITHUB_EVENT_NAME') not in ('push','workflow_dispatch'):
        raise ValueError('Trusted branch event required')
    if not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})',env.get('GITHUB_SHA','')):
        raise ValueError('Exact GitHub commit required')
    if any(not re.fullmatch(r'[1-9][0-9]*',env.get(k,'')) for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT')):
        raise ValueError('Exact GitHub run and attempt required')
    return {'platform':'github','repository':REPOSITORY,'commit':env['GITHUB_SHA'],
            'run_id':env['GITHUB_RUN_ID'],'run_attempt':env['GITHUB_RUN_ATTEMPT'],'job':expected_job}



VOICE_WORKFLOW = 'Hospitality V4 scoped native voice transcript readback'
VOICE_BRANCH = 'refs/heads/qualification/tari-voice-read-admission-20261217'


def validate_voice(env):
    required = {'CI':'true','GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':REPOSITORY,
                'GITHUB_REPOSITORY_ID':'1498891738','GITHUB_REF':VOICE_BRANCH,
                'GITHUB_WORKFLOW':VOICE_WORKFLOW,'GITHUB_JOB':'native_voice_readback',
                'RUNNER_ENVIRONMENT':'github-hosted','GITHUB_EVENT_NAME':'push'}
    if any(env.get(k)!=v for k,v in required.items()) or env.get('LIFELINE_RUNTIME_MODE','publisher')!='publisher':
        raise ValueError('Unexpected scoped native voice context')
    if not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})',env.get('GITHUB_SHA','')):
        raise ValueError('Exact GitHub commit required')
    if any(not re.fullmatch(r'[1-9][0-9]*',env.get(k,'')) for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT')):
        raise ValueError('Exact GitHub run and attempt required')
    return {'classification':'SCOPED_VOICE_FIXTURE_CONTEXT','commit':env['GITHUB_SHA'],
            'run_id':env['GITHUB_RUN_ID'],'run_attempt':env['GITHUB_RUN_ATTEMPT'],'release_authorized':False}


GUEST_BOUND_WORKFLOW = 'Hospitality V4 guest-bound shift reconciliation'
GUEST_BOUND_BRANCH = 'refs/heads/qualification/phase1-guest-bound-shift-reconciliation-20261218'

def validate_guest_bound_probe(env):
    required={'CI':'true','GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':REPOSITORY,
              'GITHUB_REPOSITORY_ID':'1498891738','GITHUB_REF':GUEST_BOUND_BRANCH,
              'GITHUB_WORKFLOW':GUEST_BOUND_WORKFLOW,'GITHUB_JOB':'native_guest_bound_shift',
              'RUNNER_ENVIRONMENT':'github-hosted','GITHUB_EVENT_NAME':'push',
              'LIFELINE_RUNTIME_MODE':'publisher','LIFELINE_QUALIFICATION_MODE':'guest-bound-shift'}
    if any(env.get(k)!=v for k,v in required.items()):
        raise ValueError('Unexpected native master fixture context')
    if not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})',env.get('GITHUB_SHA','')) or any(not re.fullmatch(r'[1-9][0-9]*',env.get(k,'')) for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT')):
        raise ValueError('Exact fixture commit/run required')
    return True

def native_runtime(env):
    if env.get('GITHUB_WORKFLOW')==GUEST_BOUND_WORKFLOW or env.get('GITHUB_REF')==GUEST_BOUND_BRANCH:
        validate_guest_bound_probe(env)
        return '/home/frappe/frappe-bench'
    mode=env.get('LIFELINE_RUNTIME_MODE','publisher')
    if mode=='publisher':
        if env.get('GITHUB_WORKFLOW')==VOICE_WORKFLOW:
            validate_voice(env)
        else:
            validate(env,'native_erpnext_baseline')
        return '/home/frappe/frappe-bench'
    if mode=='ubuntu-combined':
        if env.get('GITHUB_REPOSITORY_ID')!='1498891738' or env.get('GITHUB_WORKFLOW')!='Hospitality V4 Ubuntu patched service image integration':
            raise ValueError('Exact combined-image qualification workflow required')
        validate(env,'exact_python_install')
        return '/work/bench'
    raise ValueError('Unknown native runtime mode')


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Expected qualification job name')
    if sys.argv[1]=='native-runtime':
        print(native_runtime(os.environ))
    else:
        print(json.dumps(validate(os.environ,sys.argv[1]),sort_keys=True))
