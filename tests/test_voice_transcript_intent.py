import unittest
from lifeline_hospitality.offline_intent import select_read


class VoiceTranscriptIntentTests(unittest.TestCase):
    def test_qualified_read_transcripts(self):
        for transcript, expected in (
            ('Which rooms are available now?', 'rooms.list_available'),
            ('Which rooms are available now.', 'rooms.list_available'),
            ('Which stays are overdue?', 'stays.list_due'),
            ('Which stays are overdue.', 'stays.list_due'),
        ):
            with self.subTest(transcript=transcript):
                self.assertEqual(select_read(transcript), expected)

    def test_unsupported_and_ambiguous_transcripts_abstain(self):
        for transcript in ('[BLANK_AUDIO]', '', 'Show the guest folio.',
                           'Do not process a payment.', 'Process a payment.',
                           'Do not check out this guest.', 'Check out this guest.',
                           'Which games are overdue?', 'Which they are overdue.',
                           'Which stays are overdue and check them out?',
                           'Which stays are overdue..', 'Which stays are overdue?!'):
            with self.subTest(transcript=transcript):
                self.assertIsNone(select_read(transcript))
