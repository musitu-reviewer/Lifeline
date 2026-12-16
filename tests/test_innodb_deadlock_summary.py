import importlib.util
from pathlib import Path
import json
import unittest

spec=importlib.util.spec_from_file_location("innodb_summary",Path(__file__).resolve().parents[1]/"ci/innodb_deadlock_summary.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

class DeadlockSummary(unittest.TestCase):
    def test_known_lock_classification_without_raw_data(self):
        sample="""LATEST DETECTED DEADLOCK
*** (1) TRANSACTION:
SELECT 'PRIVATE-EXAMPLE'
RECORD LOCKS space id 7 page no 1 n bits 80 index PRIMARY of table `db`.`tabLifeline Command` lock_mode X locks gap before rec insert intention waiting
*** (2) TRANSACTION:
RECORD LOCKS space id 7 page no 1 n bits 80 index PRIMARY of table `db`.`tabAccount` lock mode S locks rec but not gap
*** WE ROLL BACK TRANSACTION (1)
------------
TRANSACTIONS
"""
        result=mod.summarize(sample)
        self.assertEqual(result["known_lock_tables"],["Lifeline Command","Account"])
        self.assertEqual(result["lock_mode_counts"]["insert_intention"],1)
        self.assertEqual(result["transactions_described"],2)
        self.assertTrue(result["victim_selected"])
        self.assertNotIn("PRIVATE-EXAMPLE",json.dumps(result))
    def test_missing_section(self):
        self.assertFalse(mod.summarize("TRANSACTIONS")["deadlock_section_present"])
