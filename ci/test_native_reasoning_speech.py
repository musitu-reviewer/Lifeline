"""The exact native model result must remain authoritative through speech rendering."""
import unittest
from voice_output import spoken_readback

class NativeReasoningSpeech(unittest.TestCase):
    def test_actual_gateway_schema(self):
        import voice_output
        self.assertTrue(callable(getattr(voice_output,'model_readback',None)), 'Native model readback adapter missing')
        model_readback=voice_output.model_readback
        result=dict(tool='rooms.list_available',rooms=['TEST-01'],as_of='2026-12-17T12:00:00Z',classification='SYNTHETIC',authority='Frappe room board',mutation=False)
        self.assertEqual(spoken_readback(model_readback(result)),'Room test zero one is available.')
        self.assertEqual(spoken_readback(model_readback({'status':'ABSTAIN','mutation':False})),'I cannot answer that request.')
        for bad in (dict(result,mutation=True),dict(result,authority='model'),dict(result,classification='CUSTOMER'),dict(result,mode='OFFLINE_TEXT_ONLY'),dict(result,tool='payment.create'),{'status':'ABSTAIN','mutation':False,'rooms':['TEST-01']}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                spoken_readback(model_readback(bad))
