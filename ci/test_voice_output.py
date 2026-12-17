import unittest
from voice_output import spoken_readback

class VoiceOutput(unittest.TestCase):
    def test_authoritative_room_readback(self):
        base=dict(mutation=False, mode='OFFLINE_TEXT_ONLY', authority='Frappe room board', as_of='2026-12-17T12:00:00Z')
        self.assertEqual(spoken_readback(dict(base,tool='rooms.list_available',rooms=['TEST-01'])), 'Available rooms: test zero one.')
        self.assertEqual(spoken_readback(dict(base,tool='stays.list_due',rooms=['TEST-02'])), 'Overdue stays: test zero two.')
    def test_abstain_and_untrusted_payload(self):
        self.assertEqual(spoken_readback(dict(status='ABSTAIN',mutation=False,mode='OFFLINE_TEXT_ONLY')), 'I cannot answer that request.')
        base=dict(mutation=False,mode='OFFLINE_TEXT_ONLY',authority='Frappe room board',as_of='2026-12-17T12:00:00Z',tool='rooms.list_available',rooms=['TEST-01'])
        for row in (dict(base,mutation=True),dict(base,authority='model'),dict(base,rooms=['guest name']),dict(base,rooms=['TEST-01','TEST-01']),dict(base,tool='payment.create')):
            with self.subTest(row=row), self.assertRaises(ValueError): spoken_readback(row)
