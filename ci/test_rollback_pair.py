import unittest
from rollback_pair import verify_pair

class TestPair(unittest.TestCase):
    def setUp(self):
        self.s = dict(classification='SCOPED_NATIVE_APPLICATION_UPGRADE_ROLLBACK', prior_commit='a'*64, target_commit='b'*64, prior_wheel_sha256='c'*64,target_wheel_sha256='d'*64, upgrade_exit=0, scenario='success',controlled_failure=False,rollback='PASS',restored_database='PASS',replays_each_stage=100,duplicates=0,runtime='PUBLISHER_BASELINE_ONLY',physical_host='NOT_RUN',production_key_custody='NOT_RUN',release_authorized=False)
        self.f = dict(self.s,scenario='failed-post-migration',controlled_failure=True,upgrade_exit=86,prior_wheel_sha256='e'*64,target_wheel_sha256='f'*64)
    def test_distinct_wheel_bytes_not_conflated(self):
        self.assertFalse(verify_pair(self.s,self.f).get('same_wheel_pair',True))
    def test_natural_failure_rejected(self):
        self.f['controlled_failure']=False
        with self.assertRaises(ValueError): verify_pair(self.s,self.f)
    def test_source_mismatch_rejected(self):
        self.f['target_commit']='0'*64
        with self.assertRaises(ValueError): verify_pair(self.s,self.f)
    def test_duplicate_rejected(self):
        self.f['duplicates']=1
        with self.assertRaises(ValueError): verify_pair(self.s,self.f)
    def test_boolean_exit_rejected(self):
        self.s['upgrade_exit']=False
        with self.assertRaises(ValueError): verify_pair(self.s,self.f)
    def test_interrupted_scenario_requires_real_checkpoint_and_identical_wheels(self):
        import rollback_pair
        self.assertTrue(callable(getattr(rollback_pair,'verify_triplet',None)), 'Interrupted native upgrade verifier missing')
        failed=dict(self.f,prior_wheel_sha256=self.s['prior_wheel_sha256'],target_wheel_sha256=self.s['target_wheel_sha256'])
        interrupted=dict(failed,scenario='interrupted-post-migration',upgrade_exit=143,controlled_failure=False,interrupted=True,migration_checkpoint='PASS',interrupted_worker_exit=143)
        result=rollback_pair.verify_triplet(self.s,failed,interrupted)
        self.assertTrue(result['same_wheel_pair'])
        self.assertEqual(result['interrupted_native_rehearsal'],'PASS_SCOPED')
        self.assertEqual(result['full_runtime_rollback'],'NOT_RUN')
        for change in (dict(interrupted=False),dict(migration_checkpoint='NOT_RUN'),dict(interrupted_worker_exit=0),dict(upgrade_exit=86),dict(target_wheel_sha256='f'*64),dict(duplicates=1)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                rollback_pair.verify_triplet(self.s,failed,dict(interrupted,**change))
if __name__=='__main__': unittest.main()
