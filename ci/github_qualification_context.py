"""Verify the genuine GitHub execution context for synthetic qualification only."""
import json
import os
import re
import sys

REPOSITORY = 'musitu-reviewer/Lifeline'
BRANCH = 'refs/heads/integration/hospitality-v4-github-20261216'
JOBS = frozenset(('source_snapshot','unit_testing','ubuntu_p0_dual_scan','native_image_provenance','native_erpnext_baseline','financial_pdf_extraction_regression','client_pending_request_regression','scoped_candidate_evidence'))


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


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Expected qualification job name')
    print(json.dumps(validate(os.environ,sys.argv[1]),sort_keys=True))
