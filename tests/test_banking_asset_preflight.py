import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'ci'))
from banking_asset_preflight import failed_assets

class BankingAssetDiagnostics(unittest.TestCase):
    def test_exact_static_failures_only(self):
        rows=[{'path':'/assets/erpnext/banking/assets/index-abc.js','status':404},
              {'path':'/assets/erpnext/banking/assets/chunk-xyz.css','status':500},
              {'path':'/assets/erpnext/banking/assets/ok.js','status':200},
              {'path':'/api/method/frappe.auth.get_logged_user','status':403},
              {'path':'/assets/erpnext/banking/assets/file.js?token=synthetic','status':404}]
        self.assertEqual(failed_assets(rows),[{'path':'/assets/erpnext/banking/assets/chunk-xyz.css','status':500},{'path':'/assets/erpnext/banking/assets/index-abc.js','status':404}])
    def test_reject_ambiguous_paths(self):
        paths=['/assets/erpnext/banking/../private.js','/assets/erpnext/banking/%2e%2e/file.js','/assets/erpnext/banking/assets/a.js#x','https://example.test/assets/erpnext/banking/a.js','/assets/erpnext/banking/assets/a.json']
        self.assertEqual(failed_assets([{'path':p,'status':404} for p in paths]),[])
    def test_bound_and_deduplicate(self):
        p='/assets/erpnext/banking/assets/a.js'
        self.assertEqual(failed_assets([{'path':p,'status':404}]*100),[{'path':p,'status':404}])
        with self.assertRaises(ValueError): failed_assets([{'path':p,'status':404}]*1025)
