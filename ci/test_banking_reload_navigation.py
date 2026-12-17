"""Bounded browser navigation evidence; external Selenium boundary only."""
import unittest
import native_browser_acceptance as acceptance

ORIGIN="https://lifeline-v4.test:18080"

class Browser:
    def __init__(self,url,data):
        self.current_url=url
        self.data=data
        self.calls=0
    def execute_script(self,script,*args):
        self.asserted_actor=args
        
        self.calls+=1
        return self.data

class ReloadEvidence(unittest.TestCase):
    def setUp(self):
        self.assertTrue(callable(getattr(acceptance,'banking_reload_snapshot',None)), 'Banking reload evidence contract absent')
    def test_distinguishes_banking_and_redirected_login_without_leaking_url(self):
        payload={"navigation_type":"reload","response_status":200,"redirect_count":1,
                 "boot_actor_matches":False,"banking_root_present":False,"unexpected":"private"}
        for path,route in (("/banking","BANKING"),("/banking/","BANKING_TRAILING_SLASH"),
                           ("/login?redirect-to=%2Fbanking&private=not-for-evidence","LOGIN"),
                           ("/desk","DESK"),("/","ROOT"),("/some-private-path","OTHER_SAME_ORIGIN")):
            with self.subTest(route=route):
                d=Browser(ORIGIN+path,payload)
                self.assertEqual(acceptance.banking_reload_snapshot(d,ORIGIN),{
                    "route":route,"navigation_type":"reload","response_status":200,
                    "redirect_count":1,"boot_actor_matches":False,"banking_root_present":False})
                self.assertEqual(d.calls,1)
    def test_refuses_foreign_origin_and_unbounded_fields(self):
        d=Browser("https://other.invalid/path?private=hidden",{})
        self.assertEqual(acceptance.banking_reload_snapshot(d,ORIGIN),{"route":"OTHER_ORIGIN"})
        self.assertEqual(d.calls,0)
        d=Browser(ORIGIN+"/banking",{"navigation_type":"private","response_status":"secret",
                                   "redirect_count":999999,"boot_actor_matches":"private",
                                   "banking_root_present":None})
        self.assertEqual(acceptance.banking_reload_snapshot(d,ORIGIN),{
            "route":"BANKING","navigation_type":"UNKNOWN","response_status":None,
            "redirect_count":None,"boot_actor_matches":None,"banking_root_present":None})

if __name__=="__main__": unittest.main()
