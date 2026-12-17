import unittest
from voice_output import spoken_readback, output_matches

class VoiceOutput(unittest.TestCase):
    def test_authoritative_room_readback(self):
        base=dict(mutation=False, mode='OFFLINE_TEXT_ONLY', authority='Frappe room board', as_of='2026-12-17T12:00:00Z')
        self.assertEqual(spoken_readback(dict(base,tool='rooms.list_available',rooms=['TEST-01'])), 'Room test zero one is available.')
        self.assertEqual(spoken_readback(dict(base,tool='stays.list_due',rooms=['TEST-02'])), 'The stay in room test zero two is past the scheduled end time.')
    def test_abstain_and_untrusted_payload(self):
        self.assertEqual(spoken_readback(dict(status='ABSTAIN',mutation=False,mode='OFFLINE_TEXT_ONLY')), 'I cannot answer that request.')
        base=dict(mutation=False,mode='OFFLINE_TEXT_ONLY',authority='Frappe room board',as_of='2026-12-17T12:00:00Z',tool='rooms.list_available',rooms=['TEST-01'])
        for row in (dict(base,mutation=True),dict(base,authority='model'),dict(base,rooms=['guest name']),dict(base,rooms=['TEST-01','TEST-01']),dict(base,tool='payment.create')):
            with self.subTest(row=row), self.assertRaises(ValueError): spoken_readback(row)

    def test_output_transcription_preserves_room_identity_and_meaning(self):
        expected='Room test zero one is available.'
        for actual in ('Room test zero one is available.', 'Room test 01 is available.', 'Room test 0-1 is available.'):
            self.assertTrue(output_matches(actual,expected),actual)
        for actual in ('Room test 02 is available.', 'Room test 1 is available.', 'Room test 01 is unavailable.', 'Room test 01 is available. Room test 02.', 'Room test 001 is available.'):
            self.assertFalse(output_matches(actual,expected),actual)
        self.assertTrue(output_matches('The stay in room test 02 is past the scheduled end time.', 'The stay in room test zero two is past the scheduled end time.'))
        self.assertFalse(output_matches('Over you Spain. Test 0-2.', 'The stay in room test zero two is past the scheduled end time.'))
        self.assertFalse(output_matches('The stay in room test 02 is over you.', 'The stay in room test zero two is past the scheduled end time.'))
        self.assertFalse(output_matches('I can answer that request.', 'I cannot answer that request.'))

    def test_empty_and_multiple_room_readbacks(self):
        base=dict(mutation=False,mode='OFFLINE_TEXT_ONLY',authority='Frappe room board',as_of='2026-12-17T12:00:00Z')
        self.assertEqual(spoken_readback(dict(base,tool='rooms.list_available',rooms=[])), 'No rooms are available.')
        self.assertEqual(spoken_readback(dict(base,tool='stays.list_due',rooms=[])), 'No stays are overdue.')
        self.assertEqual(spoken_readback(dict(base,tool='rooms.list_available',rooms=['TEST-01','TEST-02'])), 'Rooms test zero one and test zero two are available.')
