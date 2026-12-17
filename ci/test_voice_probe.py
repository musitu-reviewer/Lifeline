import unittest
from voice_probe import evaluate


class VoiceProbeTests(unittest.TestCase):
    def test_inaccurate_recognition_is_rejected(self):
        self.assertFalse(evaluate([('Which rooms are available now?', 'you are like little ah')])['exact_match_pass'])

    def test_exact_transcription_and_nonempty_corpus(self):
        self.assertTrue(evaluate([('Rooms available now?', 'rooms available now')])['exact_match_pass'])
        self.assertFalse(evaluate([])['exact_match_pass'])
