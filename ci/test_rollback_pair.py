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
if __name__=='__main__': unittest.main()
