"""Mount userspace evidence is scoped to exact file bytes, never a host-policy waiver."""
import copy,unittest
try:
    from verify_mount_closure import verify
except ImportError:
    verify=None
class MountClosure(unittest.TestCase):
    def setUp(self):
        self.image="sha256:"+"a"*64
        self.rows=[]
        files={}
        for name in ("mount","umount","findmnt","unshare"):
            for path,digest,size in (("/usr/bin/"+name,"b"*64,100),("/usr/lib/x86_64-linux-gnu/libc.so.6","c"*64,200),("/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2","d"*64,300)):
                dest=path if path.startswith("/usr/bin") else ("/lib64/ld-linux-x86-64.so.2" if "ld-linux" in path else "/lib/x86_64-linux-gnu/libc.so.6")
                self.rows.append({"binary":name,"source":path,"guest":dest,"sha256":digest,"bytes":size})
                files[path]={"location":{"path":path},"metadata":{"type":"RegularFile","size":size},"digests":[{"algorithm":"sha256","value":digest}]}
        self.sbom={"source":{"type":"image","metadata":{"imageID":self.image}},"files":list(files.values())}
    def test_all_four_binaries_and_linked_files_match(self):
        self.assertTrue(callable(verify),"Exact mount closure verifier absent")
        result=verify(self.sbom,self.image,self.rows)
        self.assertEqual(result["userspace_identity"],"PASS_SCOPED")
        self.assertEqual(result["guest_mount_execution"],"NOT_RUN")
        self.assertFalse(result["release_authorized"])
    def test_drift_missing_binary_loader_or_wrong_image_rejected(self):
        self.assertTrue(callable(verify),"Exact mount closure verifier absent")
        for case in ("drift","missing_binary","loader","image","duplicate","wrong_guest_path"):
            with self.subTest(case=case):
                b=copy.deepcopy(self.sbom);r=copy.deepcopy(self.rows)
                if case=="drift":r[0]["sha256"]="0"*64
                elif case=="missing_binary":r=[x for x in r if x["binary"]!="mount"]
                elif case=="loader":r=[x for x in r if "ld-linux" not in x["source"]]
                elif case=="image":b["source"]["metadata"]["imageID"]="sha256:"+"e"*64
                elif case=="duplicate":r.append(r[0])
                elif case=="wrong_guest_path":r[0]["guest"]="/etc/passwd"
                with self.assertRaises(ValueError):verify(b,self.image,r)
if __name__=="__main__":unittest.main()
