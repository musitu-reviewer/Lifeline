"""Compare scoped rollback reports without conflating separately built wheels."""
import re


def verify_pair(success, failed):
    for row, scenario, exit_code, controlled in ((success, 'success', 0, False), (failed, 'failed-post-migration', 86, True)):
        expected = dict(classification='SCOPED_NATIVE_APPLICATION_UPGRADE_ROLLBACK', scenario=scenario, rollback='PASS', restored_database='PASS', runtime='PUBLISHER_BASELINE_ONLY', physical_host='NOT_RUN', production_key_custody='NOT_RUN')
        if any(row.get(k) != v for k, v in expected.items()) or row.get('release_authorized') is not False or row.get('controlled_failure') is not controlled:
            raise ValueError('Incorrect rollback scope or scenario')
        for k, v in (('upgrade_exit', exit_code), ('replays_each_stage', 100), ('duplicates', 0)):
            if type(row.get(k)) is not int or row[k] != v:
                raise ValueError('Incorrect rollback acceptance count or exit')
        for k in ('prior_commit', 'target_commit', 'prior_wheel_sha256', 'target_wheel_sha256'):
            if not isinstance(row.get(k), str) or not re.fullmatch(r'[0-9a-f]{64}', row[k]):
                raise ValueError('Missing exact source or wheel identity')
        if row['prior_commit'] == row['target_commit'] or row['prior_wheel_sha256'] == row['target_wheel_sha256']:
            raise ValueError('Prior and target identities must differ')
    if any(success[k] != failed[k] for k in ('prior_commit', 'target_commit')):
        raise ValueError('Rollback source revisions differ')
    keys = ('prior_wheel_sha256', 'target_wheel_sha256')
    return dict(classification='SCOPED_PAIRED_ROLLBACK_REVIEW_NOT_RELEASE', prior_commit=success['prior_commit'], target_commit=success['target_commit'], success_wheels={k:success[k] for k in keys}, failed_scenario_wheels={k:failed[k] for k in keys}, same_wheel_pair=all(success[k]==failed[k] for k in keys), full_runtime_rollback='NOT_RUN', release_authorized=False)

def verify_triplet(success, failed, interrupted):
    result = verify_pair(success, failed)
    if (interrupted.get('scenario') != 'interrupted-post-migration'
            or interrupted.get('interrupted') is not True
            or interrupted.get('migration_checkpoint') != 'PASS'
            or interrupted.get('controlled_failure') is not False
            or type(interrupted.get('upgrade_exit')) is not int or interrupted['upgrade_exit'] != 143
            or type(interrupted.get('interrupted_worker_exit')) is not int or interrupted['interrupted_worker_exit'] != 143):
        raise ValueError('Missing actual interrupted post-migration checkpoint')
    # Reuse common scoped native recovery, source, count and wheel validation.
    common = dict(interrupted, scenario='failed-post-migration', upgrade_exit=86, controlled_failure=True)
    third = verify_pair(success, common)
    if not result['same_wheel_pair'] or not third['same_wheel_pair']:
        raise ValueError('Native rehearsal wheel bytes differ')
    result['interrupted_native_rehearsal'] = 'PASS_SCOPED'
    result['interrupted_scenario_wheels'] = third['failed_scenario_wheels']
    return result
