"""Scope regression for the exact-image Tari evidence verifier."""
import copy,pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from verify_native_tari_gateway import check_records

def records(runtime):
    startup={"startup_inference":"PASS","latency_ms":6300.0,"startup_timeout_seconds":30,"request_timeout_seconds":5}
    native={"classification":"SCOPED_NATIVE_TARI_AUTHORITATIVE_GATEWAY","release_authorized":False,
            "native_runtime":runtime,"actual_model":"LOOPBACK_VIA_ISOLATED_UNIX_SOCKET",
            "authorized_readback":"PASS","persisted_state_unchanged":True,"financial_mutations":0,
            "unauthorized_actors_denied":["Guest","Administrator"],"unsupported_requests_denied":3,
            "startup":startup.copy(),"physical_audio":"NOT_RUN","exact_scanned_combined_image":"NOT_RUN",
            "probes":[{"expected":v,"readback":"PASS","latency_ms":1500.0} for v in
                      ("rooms.list_available","stays.list_due","ABSTAIN","ABSTAIN","ABSTAIN")]}
    return [{"classification":"SCOPED_NATIVE_TARI_STARTUP_INFERENCE","release_authorized":False,**startup},native]

class GatewayEvidenceScope(unittest.TestCase):
    def test_existing_publisher_scope_remains_valid(self):
        self.assertEqual(check_records(records("PUBLISHER_FIXTURE"))["authorized_readback"],"PASS")
    def test_combined_scope_requires_actual_combined_fixture(self):
        self.assertEqual(check_records(records("UBUNTU_COMBINED_FIXTURE"),combined=True)["authorized_readback"],"PASS")
        with self.assertRaises(ValueError):
            check_records(records("PUBLISHER_FIXTURE"),combined=True)
        with self.assertRaises(ValueError):
            check_records(records("UBUNTU_COMBINED_FIXTURE"))
    def test_combined_scope_keeps_safety_and_latency_gates(self):
        baseline=records("UBUNTU_COMBINED_FIXTURE")
        for key,value in (("financial_mutations",1),("persisted_state_unchanged",False),
                          ("unauthorized_actors_denied",["Guest"]),("physical_audio","PASS"),
                          ("release_authorized",True),("exact_scanned_combined_image","PASS")):
            candidate=copy.deepcopy(baseline);candidate[1][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                check_records(candidate,combined=True)
        candidate=copy.deepcopy(baseline);candidate[1]["probes"][0]["latency_ms"]=5001
        with self.assertRaises(ValueError):
            check_records(candidate,combined=True)

if __name__=="__main__":unittest.main()
