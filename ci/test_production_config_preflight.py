"""Production onboarding metadata must not enable a synthetic runtime."""
import copy,unittest
try:
    from production_config_preflight import validate
except ImportError:
    validate=None

class ProductionConfig(unittest.TestCase):
    def setUp(self):
        self.cfg={
            "schema_version":1,"property_id":"test-property","site":"hotel.example.com",
            "runtime":{"source_commit":"a"*64,"app_image_id":"sha256:"+"b"*64,"model_image_id":"sha256:"+"c"*64},
            "finance":{"company":"Example Hotel Company","currency":"USD","database_timezone":"UTC","business_timezone":"Africa/Harare","item":"Accommodation Service","price_list":"Hotel USD Selling","income_account":"Room Revenue","receivable_account":"Trade Receivables","cash_account":"Reception Cash","bank_account":"Hotel Bank","cost_center":"Reception","cash_mode":"Cash","bank_mode":"Bank Transfer","tax_review_reference":"finance-review-001","fiscal_review_reference":"fiscal-review-001"},
            "access":{"reception_roles":["Lifeline Reception"],"manager_roles":["Lifeline Manager"],"administrator_identity":"admin@example.com","reception_identity":"reception@example.com","manager_identity":"manager@example.com"},
            "custody":{"database_credential_ref":"custody:database","site_encryption_ref":"custody:site","backup_key_ref":"custody:backup","recovery_credential_ref":"custody:recovery","primary_custodian":"operator-01","recovery_custodian":"operator-02","rpo_minutes":60,"rto_minutes":240},
            "deployment":{"database_host":"127.0.0.1","tls_required":True,"persistent_database":True,"persistent_site_files":True,"offline_model":True,"external_tools_enabled":False,"provider_payments_enabled":False},
            "approval_references":{"property_owner":"owner-review-001","financial_mapping":"finance-review-002","privacy":"privacy-review-001","production_path":"production-review-001"}
        }
    def test_complete_shape_remains_non_authorizing(self):
        self.assertTrue(callable(validate),"Production configuration preflight absent")
        result=validate(self.cfg)
        self.assertEqual(result["configuration_shape"],"PASS_SCOPED")
        self.assertFalse(result["release_authorized"])
        self.assertFalse(result["production_admission"])
        self.assertEqual(result["native_master_readback"],"NOT_RUN")
        self.assertNotIn("finance",result)
        self.assertEqual(len(result["configuration_sha256"]),64)
    def test_unsafe_or_incomplete_configuration_denied(self):
        self.assertTrue(callable(validate),"Production configuration preflight absent")
        changes=[("site",None,"lifeline-v4.test"),("site",None,"http://hotel.example.com"),("finance","company","LIFELINE SYNTHETIC"),("finance","price_list","TBD"),("finance","cash_account","Trade Receivables"),("finance","currency","ZWL"),("finance","database_timezone","Africa/Harare"),("access","manager_identity","reception@example.com"),("access","administrator_identity","Administrator"),("custody","backup_key_ref","plaintext-password"),("custody","recovery_custodian","operator-01"),("custody","rpo_minutes",True),("deployment","tls_required",False),("deployment","provider_payments_enabled",True),("approval_references","privacy",""),("runtime","app_image_id","latest")]
        for group,key,value in changes:
            with self.subTest(group=group,key=key,value=value):
                cfg=copy.deepcopy(self.cfg)
                if key is None:cfg[group]=value
                else:cfg[group][key]=value
                with self.assertRaises(ValueError):validate(cfg)
        cfg=copy.deepcopy(self.cfg);cfg["custody"]["password"]="secret"
        with self.assertRaises(ValueError):validate(cfg)
        cfg=copy.deepcopy(self.cfg);del cfg["approval_references"]["privacy"]
        with self.assertRaises(ValueError):validate(cfg)
if __name__=="__main__":unittest.main()
