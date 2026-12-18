"""Non-writing B2 admission; synthetic S3 responses only."""
import unittest
from unittest.mock import Mock
try:
    from b2_storage_preflight import admission
except ImportError:
    admission=None

class B2Admission(unittest.TestCase):
    def test_private_encrypted_bucket_only(self):
        self.assertTrue(callable(admission),"B2 storage admission missing")
        owner={"ID":"synthetic-owner"}
        call=Mock(side_effect=[
            {"Owner":owner,"Grants":[{"Grantee":{"Type":"CanonicalUser",**owner},"Permission":"FULL_CONTROL"}]},
            {"ServerSideEncryptionConfiguration":{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}},
            {"IsTruncated":False,"Versions":[{"Size":10}],"DeleteMarkers":[]},
            {"IsTruncated":False,"Uploads":[]}
        ])
        result=admission("s3.us-west-004.backblazeb2.com",call)
        self.assertEqual(result["private_bucket"],"PASS")
        self.assertEqual(result["server_side_encryption"],"PASS")
        self.assertEqual(result["stored_version_bytes"],10)
        self.assertFalse(result["archive_uploaded"])
        self.assertFalse(result["release_authorized"])
        self.assertEqual([c.args[2] for c in call.call_args_list],["get-bucket-acl","get-bucket-encryption","list-object-versions","list-multipart-uploads"])
    def test_untrusted_endpoint_denied_before_credentials_used(self):
        self.assertTrue(callable(admission),"B2 storage admission missing")
        call=Mock()
        for endpoint in ("https://s3.us-west-004.backblazeb2.com.evil.example","http://s3.us-west-004.backblazeb2.com","https://user@s3.us-west-004.backblazeb2.com","https://s3.us-west-004.backblazeb2.com/other"):
            with self.subTest(endpoint=endpoint),self.assertRaises(ValueError):
                admission(endpoint,call)
        call.assert_not_called()
    def test_public_grant_denied(self):
        self.assertTrue(callable(admission),"B2 storage admission missing")
        call=Mock(return_value={"Owner":{"ID":"synthetic"},"Grants":[{"Grantee":{"Type":"Group","URI":"http://acs.amazonaws.com/groups/global/AllUsers"},"Permission":"READ"}]})
        with self.assertRaises(ValueError):
            admission("https://s3.us-west-004.backblazeb2.com",call)
        self.assertEqual(call.call_count,1)
if __name__=="__main__":unittest.main()
