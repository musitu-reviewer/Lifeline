"""Read-only native master validation, not authorization to post."""
import copy
import unittest
from test_production_config_preflight import ProductionConfig
try:
    from production_master_preflight import inspect_masters
except ImportError:
    inspect_masters=None

class NativeMasterPreflight(unittest.TestCase):
    def setUp(self):
        fixture=ProductionConfig();fixture.setUp();self.cfg=fixture.cfg
        f=self.cfg["finance"];a=self.cfg["access"];company=f["company"]
        self.records={
            ("Company",company):{"name":company,"default_currency":"USD"},
            ("Price List",f["price_list"]):{"name":f["price_list"],"currency":"USD","selling":1,"enabled":1},
            ("Item",f["item"]):{"name":f["item"],"is_stock_item":0,"disabled":0,"is_sales_item":1},
            ("Cost Center",f["cost_center"]):{"name":f["cost_center"],"company":company,"is_group":0,"disabled":0}
        }
        for key,kind,root in (("income_account","Income Account","Income"),("receivable_account","Receivable","Asset"),("cash_account","Cash","Asset"),("bank_account","Bank","Asset")):
            self.records["Account",f[key]]={"name":f[key],"company":company,"account_currency":"USD","is_group":0,"disabled":0,"account_type":kind,"root_type":root}
        for key,kind,account in (("cash_mode","Cash","cash_account"),("bank_mode","Bank","bank_account")):
            self.records["Mode of Payment",f[key]]={"name":f[key],"enabled":1,"type":kind,"accounts":[{"company":company,"default_account":f[account]}]}
        self.roles={}
        for key,roles in (("administrator_identity",["System Manager"]),("reception_identity",["Lifeline Reception","Accounts User"]),("manager_identity",["Lifeline Manager","Accounts Manager"])):
            user=a[key]
            self.records["User",user]={"name":user,"enabled":1,"user_type":"System User"}
            self.roles[user]=roles
        self.calls=[]
    def inspect(self,site=None,timezone="UTC"):
        def read(doctype,name):
            self.calls.append((doctype,name))
            return copy.deepcopy(self.records.get((doctype,name)))
        return inspect_masters(self.cfg,site or self.cfg["site"],timezone,read,lambda name:self.roles[name])
    def test_readback_checks_all_named_masters_without_granting_admission(self):
        self.assertTrue(callable(inspect_masters),"Native master preflight absent")
        original=copy.deepcopy(self.records)
        result=self.inspect()
        self.assertEqual(result["native_master_readback"],"PASS_SCOPED")
        self.assertEqual(result["operator_role_readback"],"PASS_SCOPED")
        self.assertEqual(result["master_count"],13)
        self.assertEqual(set(self.calls),set(self.records))
        self.assertEqual(self.records,original)
        self.assertFalse(result["production_admission"])
        self.assertFalse(result["release_authorized"])
        self.assertNotIn("Example Hotel Company",str(result))
    def test_finance_drift_and_excess_privilege_are_denied(self):
        self.assertTrue(callable(inspect_masters),"Native master preflight absent")
        f=self.cfg["finance"];a=self.cfg["access"]
        for doctype,key,field,value in (
            ("Company","company","default_currency","EUR"),
            ("Price List","price_list","enabled",0),
            ("Item","item","is_stock_item",1),
            ("Cost Center","cost_center","company","Other Property"),
            ("Account","cash_account","company","Other Property"),
            ("Account","bank_account","is_group",1),
            ("Account","income_account","root_type","Expense"),
            ("Account","receivable_account","account_type","Bank"),
            ("Mode of Payment","cash_mode","accounts",[{"company":f["company"],"default_account":f["bank_account"]}]),
            ("Mode of Payment","bank_mode","accounts",[{"company":f["company"],"default_account":f["bank_account"]}]*2),
        ):
            with self.subTest(key=key,field=field):
                r=self.records[doctype,f[key]];old=r[field];r[field]=value
                try:
                    with self.assertRaises(ValueError):self.inspect()
                finally:r[field]=old
        for name,roles in ((a["reception_identity"],["Lifeline Reception","Accounts User","System Manager"]),(a["manager_identity"],["Lifeline Reception","Accounts User"])):
            old=self.roles[name];self.roles[name]=roles
            try:
                with self.assertRaises(ValueError):self.inspect()
            finally:self.roles[name]=old
        for site,zone in (("other.example.com","UTC"),(self.cfg["site"],"Africa/Harare")):
            with self.assertRaises(ValueError):self.inspect(site,zone)
        del self.records["Account",f["cash_account"]]
        with self.assertRaises(ValueError):self.inspect()
if __name__=="__main__":unittest.main()
