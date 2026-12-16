import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"hardware"))
from offline_voice_probe import exact_room_utterance
class SyntheticSpeechMeaningTests(unittest.TestCase):
    def test_identical_number_renderings(self):
        for text in ("Room seven is due.","Room 7 is due."," room seven is due "):
            self.assertTrue(exact_room_utterance(text))
    def test_wrong_room_or_action_rejected(self):
        for text in ("Room 8 is due.","Room seven is paid.","Room 7 is not due.","Room 7 is due. Pay now.","Room 17 is due.",""):
            self.assertFalse(exact_room_utterance(text))
