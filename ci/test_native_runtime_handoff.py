"""Encrypted native transition handoff: authentic data and fail-closed recovery."""
import base64
import copy
import hashlib
import unittest
try:
    from native_runtime_handoff import seal,unseal
except ImportError:
    seal=unseal=None

class NativeHandoff(unittest.TestCase):
    def setUp(self):
        self.ctx={"repository":"musitu-reviewer/Lifeline","run":"123","attempt":"1","scenario":"success","prior":"sha256:"+"a"*64,"target":"sha256:"+"b"*64}
        self.key=b"K"*32
        rows=[]
        for path,data in (("public/files/test.txt",b"synthetic"),("private/files/test.txt",b"fixture")):
            rows.append({"path":path,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"data_b64":base64.b64encode(data).decode()})
        self.payload={"db_name":"lifeline_full_transition","sql_b64":base64.b64encode(b"CREATE DATABASE lifeline_full_transition;").decode(),"fixture_config":{"lifeline_synthetic_demo":1,"lifeline_accounting_fixture":{"company":"LIFELINE SYNTHETIC"},"lifeline_bank_fixture":{}},"state":{"room":"TEST-01","counts":{"Payment Entry":1,"Sales Invoice":1,"Lifeline Receipt Intent":1},"ledger":{"invoice":{},"payment":{}}},"site_files":rows}
    def test_authentic_backup_recovers_exact_payload(self):
        self.assertTrue(callable(seal) and callable(unseal),"Native runtime handoff missing")
        data=seal(self.key,self.ctx,self.payload)
        self.assertNotIn(b"CREATE DATABASE",data)
        self.assertEqual(unseal(self.key,self.ctx,data),self.payload)
        self.assertNotEqual(data,seal(self.key,self.ctx,self.payload))
    def test_tampering_wrong_context_key_and_nonfixture_denied(self):
        self.assertTrue(callable(seal) and callable(unseal),"Native runtime handoff missing")
        data=seal(self.key,self.ctx,self.payload)
        for key,ctx,cipher in ((b"X"*32,self.ctx,data),(self.key,dict(self.ctx,scenario="failed-post-migration"),data),(self.key,self.ctx,data[:-1]+bytes([data[-1]^1]))):
            with self.assertRaises(ValueError):unseal(key,ctx,cipher)
        for change in ("db","company","attachment","duplicate","empty"):
            p=copy.deepcopy(self.payload)
            if change=="db":p["db_name"]="customer"
            elif change=="company":p["fixture_config"]["lifeline_accounting_fixture"]["company"]="CUSTOMER"
            elif change=="attachment":p["site_files"][0]["path"]="../secret"
            elif change=="duplicate":p["site_files"].append(p["site_files"][0])
            elif change=="empty":p["site_files"]=[]
            with self.subTest(change=change),self.assertRaises(ValueError):seal(self.key,self.ctx,p)

if __name__=="__main__":unittest.main()
