import unittest
from cross_runner_crypto import generate_recipient,seal,unseal

CONTEXT={"repository":"musitu-reviewer/Lifeline","commit":"a"*64,"run":"123","attempt":"1","recipient_nonce":"b"*32}
PAYLOAD=b"synthetic-native-ledger-fixture"
class CrossRunnerEnvelopeTests(unittest.TestCase):
    def test_authenticated_cross_runner_roundtrip(self):
        private,public=generate_recipient()
        self.assertEqual(len(private),32)
        self.assertEqual(len(public),32)
        self.assertNotEqual(private,public)
        header,encrypted=seal(public,CONTEXT,PAYLOAD)
        self.assertNotIn(PAYLOAD,encrypted)
        self.assertGreater(len(encrypted),len(PAYLOAD))
        self.assertEqual(unseal(private,CONTEXT,header,encrypted),PAYLOAD)
    def test_wrong_recipient_and_modified_ciphertext_are_rejected(self):
        private,public=generate_recipient()
        wrong,_=generate_recipient()
        header,encrypted=seal(public,CONTEXT,PAYLOAD)
        self.assertTrue(encrypted)
        modified=bytearray(encrypted);modified[-1]^=1
        for key,cipher in ((wrong,encrypted),(private,bytes(modified))):
            with self.subTest(key_matches=key==private):
                with self.assertRaises(ValueError):unseal(key,CONTEXT,header,cipher)
    def test_context_and_header_cannot_be_substituted(self):
        private,public=generate_recipient()
        header,encrypted=seal(public,CONTEXT,PAYLOAD)
        self.assertIn("context",header)
        with self.assertRaises(ValueError):unseal(private,dict(CONTEXT,run="124"),header,encrypted)
        with self.assertRaises(ValueError):unseal(private,CONTEXT,dict(header,context=dict(CONTEXT,attempt="2")),encrypted)
if __name__=="__main__":unittest.main(verbosity=2)
