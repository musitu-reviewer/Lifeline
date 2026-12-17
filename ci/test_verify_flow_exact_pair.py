import unittest
from verify_flow_exact_pair import check

APP='sha256:'+'a'*64
MODEL='sha256:'+'b'*64

def fixture():
    identity={'classification':'SCOPED_EXACT_IMAGE_PAIR_FLOW_NOT_RELEASE','app_image_id':APP,'model_image_id':MODEL,'app_network':'none','model_network':'none','runtime_packages_reinstalled':False,'release_authorized':False}
    report={'classification':'SCOPED_FLOW_DAEMON_TENANT_SESSION_NOT_RELEASE','model_mode':'local','actual_model_execution':'PASS','daemon':'PASS','two_tenant_partition':'PASS','wrong_token_denied':True,'anonymous_denied':True,'restart_session_persistence':'PASS','post_restart_turn':'PASS','tenant_delete_isolation':'PASS','external_network':False,'tools_enabled':0,'tools_executed':0,'financial_mutations':0,'native_frappe_site_integration':'NOT_RUN','exact_final_app_image':'NOT_RUN','model_sidecar_security':'NOT_RUN','release_authorized':False}
    return identity,report

class ExactFlowPair(unittest.TestCase):
    def test_valid_scoped_pair(self):
        i,r=fixture(); self.assertEqual(check(i,r,APP,MODEL)['actual_model_execution'],'PASS')
    def test_missing_or_changed_identity_rejected(self):
        for key,value in [('app_image_id',MODEL),('model_image_id',APP),('app_network','bridge'),('model_network','bridge'),('release_authorized',True),('runtime_packages_reinstalled',True)]:
            with self.subTest(key=key):
                i,r=fixture();i[key]=value
                with self.assertRaises(ValueError):check(i,r,APP,MODEL)
    def test_unqualified_or_mutating_run_rejected(self):
        for key,value in [('actual_model_execution','NOT_RUN'),('model_mode','mock'),('tools_executed',1),('tools_enabled',1),('financial_mutations',1),('wrong_token_denied',False),('anonymous_denied',False),('restart_session_persistence','FAIL'),('external_network',True),('native_frappe_site_integration','PASS'),('release_authorized',True),('two_tenant_partition','FAIL'),('post_restart_turn','FAIL'),('tenant_delete_isolation','FAIL'),('tools_executed',False)]:
            with self.subTest(key=key):
                i,r=fixture();r[key]=value
                with self.assertRaises(ValueError):check(i,r,APP,MODEL)
    def test_malformed_id_rejected(self):
        i,r=fixture(); i['app_image_id']='tag:latest'
        with self.assertRaises(ValueError):check(i,r,'tag:latest',MODEL)
