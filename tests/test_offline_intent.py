import unittest
from lifeline_hospitality.offline_intent import select_read

class OfflineText(unittest.TestCase):
    def test_exact_read_commands(self):
        self.assertEqual(select_read("Which rooms are available?"),"rooms.list_available")
        self.assertEqual(select_read("Show due rooms"),"stays.list_due")
    def test_unknown_or_mutating_requests_abstain(self):
        for text in (None,"","x"*257,"checkout room","show due rooms and refund", "show due rooms\n", "show due rooms; pay"):
            self.assertIsNone(select_read(text))
