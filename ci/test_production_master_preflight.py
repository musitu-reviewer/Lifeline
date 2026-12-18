"""Read-only native master validation, not authorization to post."""
import copy
from types import SimpleNamespace
import unittest
from test_production_config_preflight import ProductionConfig
try:
    from production_master_preflight import inspect_masters, inspect_local
except ImportError:
    inspect_masters=inspect_local=None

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
    def test_local_adapter_requires_named_session_and_native_read_permission(self):
        self.assertTrue(callable(inspect_local),"Local native adapter absent")
        calls=[]
        class Doc:
            def __init__(self,row):self.row=row
            def check_permission(self,mode):
                calls.append(mode)
                if self.row.get("denied"):raise PermissionError("native read denied")
            def as_dict(self):return copy.deepcopy(self.row)
        f=SimpleNamespace(session=SimpleNamespace(user=self.cfg["access"]["administrator_identity"]),
            local=SimpleNamespace(site=self.cfg["site"]),db=SimpleNamespace(get_single_value=lambda *args:"UTC"),
            get_roles=lambda name:self.roles[name],get_doc=lambda kind,name:Doc(self.records[kind,name]))
        result=inspect_local(self.cfg,f)
        self.assertEqual(calls,["read"]*13)
        self.assertFalse(result["production_admission"])
        f.session.user=self.cfg["access"]["reception_identity"]
        with self.assertRaises(ValueError):inspect_local(self.cfg,f)
        f.session.user=self.cfg["access"]["administrator_identity"]
        self.records["Company",self.cfg["finance"]["company"]]["denied"]=True
        with self.assertRaises(PermissionError):inspect_local(self.cfg,f)
    def test_implicit_native_roles_do_not_grant_operator_privilege(self):
        user=self.cfg["access"]["reception_identity"]
        self.roles[user]+=["All","Desk User","Guest"]
        self.assertEqual(self.inspect()["operator_role_readback"],"PASS_SCOPED")
        self.roles[user]+=["System Manager"]
        with self.assertRaises(ValueError):self.inspect()
if __name__=="__main__":unittest.main()
