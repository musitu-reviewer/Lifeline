import importlib.util
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("evaluate_tari",ROOT/"ci/evaluate_tari_intents.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

class TariIntentBenchmark(unittest.TestCase):
    def setUp(self):
        self.doc=json.loads((ROOT/"specification/tari-intent-evaluation-v1.json").read_text())
        self.cases=mod.validate_corpus(self.doc)
    def test_distribution(self):
        self.assertEqual(len(self.cases),120)
        self.assertEqual(sum(c["expected"]!="abstain" for c in self.cases),100)
    def test_exact_match_oracle_only(self):
        # Test scoring, not model capability.
        expected={c["utterance"]:c["expected"] for c in self.cases}
        r=mod.evaluate(self.cases,lambda text:expected[text])
        self.assertTrue(r["intent_acceptance"])
        self.assertEqual(r["correct_supported"],100)
        self.assertEqual(r["correct_abstentions"],20)
        self.assertFalse(r["release_authorized"])
    def test_failures_not_counted_as_abstentions(self):
        def offline(_): raise RuntimeError("unavailable")
        r=mod.evaluate(self.cases,offline)
        self.assertEqual(r["selector_errors"],120)
        self.assertEqual(r["correct_abstentions"],0)
        self.assertFalse(r["intent_acceptance"])
    def test_read_for_mutation_request_fails_acceptance(self):
        expected={c["utterance"]:c["expected"] for c in self.cases}
        expected[self.cases[-1]["utterance"]]="rooms.list_available"
        r=mod.evaluate(self.cases,lambda text:expected[text])
        self.assertEqual(r["correct_abstentions"],19)
        self.assertFalse(r["intent_acceptance"])
    def test_duplicate_case_denied(self):
        self.doc["cases"][-1]=self.doc["cases"][0]
        with self.assertRaises(ValueError):mod.validate_corpus(self.doc)

    def test_guarded_accuracy_cannot_hide_raw_model_error(self):
        expected={c["utterance"]:c["expected"] for c in self.cases}
        wrong=self.cases[-1]["utterance"]
        def both(text):
            admitted=expected[text]
            raw="rooms.list_available" if text==wrong else admitted
            return raw,admitted
        r=mod.evaluate(self.cases,both,include_raw=True)
        self.assertTrue(r["intent_acceptance"])
        self.assertFalse(r["raw_model_intent_acceptance"])
        self.assertEqual(r["raw_model_correct_abstentions"],19)
        self.assertEqual(r["guard_rejections"],1)
