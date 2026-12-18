"""Internal handoff must bind real accepted and restored image identities, not grant release."""
import copy,unittest
from test_full_runtime_rollback_gate import receipt,acceptance,recovery
try:
    from commercial_handoff import reconcile
except ImportError:
    reconcile=None

class CommercialHandoff(unittest.TestCase):
    def setUp(self):
        r=receipt("a","b","c","d")
        r["remote_archive_readback"]="PASS"
        a=acceptance(r)
        a["raw_application_severity"]={n:{"critical":0,"high":0} for n in ("trivy","grype")}
        b=recovery(r)
        e={"classification":"SCOPED_B2_FRESH_RUNNER_RUNTIME_REIMPORT_NOT_RELEASE","app_image_id":r["app_image_id"],"model_image_id":r["model_image_id"],"original_images_absent_before_load":True,"exact_reimport":"PASS","offline_app_smoke":"PASS","offline_model_payload":"PASS","native_financial_restore":"NOT_RUN","full_runtime_upgrade_rollback":"NOT_RUN","physical_independent_host":"NOT_ESTABLISHED","release_authorized":False}
        p={"classification":"SCOPED_PAIRED_RUNTIME_LICENSE_INVENTORY_NOT_LEGAL_APPROVAL","redistribution_approved":False,"release_authorized":False}
        from runtime_license_inventory import summarize
        for name,image in (("application",r["app_image_id"]),("model_sidecar",r["model_image_id"])):
            p[name]={**summarize({"artifacts":[{"name":"demo","version":"1","type":"python","licenses":[]},{"name":"demo2","version":"1","type":"python","licenses":[{"value":"MIT"}]}]}),"image_id":image,"source_sbom_sha256":"f"*64}
        self.inputs=[r,a,b,e,p]
    def test_real_admission_remains_internal_and_lists_open_requirements(self):
        self.assertTrue(callable(reconcile),"Internal handoff reconciler absent")
        report,register=reconcile(*self.inputs)
        self.assertEqual(report["retention"],"PASS_SCOPED")
        self.assertFalse(report["release_authorized"])
        self.assertFalse(report["redistribution_authorized"])
        self.assertEqual(report["gates"]["production_application_admission"],"OPEN_SYNTHETIC_ONLY")
        self.assertEqual(report["gates"]["full_runtime_rollback"],"OPEN_PENDING_EXECUTION")
        self.assertEqual(report["license_records"],4)
        self.assertEqual(report["missing_license_declarations"],2)
        self.assertEqual(len(register),4)
    def test_unbound_image_incomplete_restore_or_license_inventory_denied(self):
        self.assertTrue(callable(reconcile),"Internal handoff reconciler absent")
        for case in ("restore","model","scan","license_image","license_count","license_approval"):
            q=copy.deepcopy(self.inputs)
            if case=="restore":q[3]["exact_reimport"]="NOT_RUN"
            elif case=="model":q[3]["model_image_id"]="sha256:"+"9"*64
            elif case=="scan":q[1]["raw_application_severity"]["grype"]["high"]=1
            elif case=="license_image":q[4]["application"]["image_id"]="sha256:"+"9"*64
            elif case=="license_count":q[4]["application"]["package_records"]=1
            elif case=="license_approval":q[4]["redistribution_approved"]=True
            with self.subTest(case=case),self.assertRaises(ValueError):reconcile(*q)
if __name__=="__main__":unittest.main()
