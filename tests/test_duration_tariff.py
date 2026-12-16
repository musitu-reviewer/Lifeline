import unittest
from lifeline_hospitality import tariff, policy

CFG={"version":"SYNTHETIC-V1","currency":"USD","hourly_minor":"500","overnight_minor":"2400",
     "max_hourly_hours":12,"overnight_start":"18:00","overnight_checkout":"10:00","grace_minutes":10}
START="2026-12-16T17:00:00Z"

class DurationTariff(unittest.TestCase):
    def test_hourly_exact_and_grace(self):
        q=tariff.duration_quote(CFG,"HOURLY",3,START)
        self.assertEqual(q["amount_minor"],"1500")
        self.assertEqual(q["due_at"],"2026-12-16T20:00:00Z")
        self.assertEqual(q["grace_until"],"2026-12-16T20:10:00Z")
        self.assertEqual(tariff.validate_duration_quote(CFG,q,"2026-12-16T17:01:00Z"),q)
    def test_overnight_local_next_day(self):
        q=tariff.duration_quote(CFG,"OVERNIGHT",None,START)
        self.assertEqual(q["due_at"],"2026-12-17T08:00:00Z")
        self.assertEqual(q["amount_minor"],"2400")
    def test_reject_invalid_or_unapproved(self):
        for mode,hours,start in [("HOURLY",True,START),("HOURLY",0,START),("HOURLY",13,START),
                ("OVERNIGHT",1,START),("OVERNIGHT",None,"2026-12-16T07:00:00Z"),("OTHER",None,START)]:
            with self.assertRaises(policy.Invalid): tariff.duration_quote(CFG,mode,hours,start)
        with self.assertRaises(policy.Invalid): tariff.duration_quote(None,"HOURLY",1,START)
    def test_quote_expiry_and_changed_amount(self):
        q=tariff.duration_quote(CFG,"HOURLY",1,START)
        with self.assertRaises(policy.Conflict): tariff.validate_duration_quote(CFG,q,"2026-12-16T17:02:00Z")
        with self.assertRaises(policy.Conflict): tariff.validate_duration_quote({**CFG,"hourly_minor":"600"},q,START)
        with self.assertRaises(policy.Conflict): tariff.validate_duration_quote(CFG,{**q,"amount_minor":"1"},START)


    def test_incremental_extension_preserves_base_and_adds_exact_charge(self):
        base=tariff.duration_quote(CFG,"HOURLY",3,START)
        approved={"version":"SYNTHETIC-EXT-1","currency":"USD","hourly_minor":"600","max_additional_hours":4}
        self.assertTrue(callable(getattr(tariff,"extension_quote",None)),"Explicit incremental tariff preview missing")
        q=tariff.extension_quote(approved,base,1,2,"2026-12-16T18:00:00Z")
        self.assertEqual(q["additional_minor"],"1200")
        self.assertEqual(q["total_minor"],"2700")
        self.assertEqual(q["due_at"],"2026-12-16T22:00:00Z")
        snapshot=tariff.apply_extension(approved,base,1,q,"2026-12-16T18:01:00Z")
        self.assertEqual(snapshot["base_quote"],base)
        self.assertEqual(snapshot["extension_quote"],q)
        self.assertEqual(snapshot["amount_minor"],"2700")
        self.assertEqual(snapshot["grace_until"],"2026-12-16T22:10:00Z")

    def test_incremental_extension_rejects_changed_terms_and_repeated_extension(self):
        base=tariff.duration_quote(CFG,"OVERNIGHT",None,START)
        approved={"version":"SYNTHETIC-EXT-1","currency":"USD","hourly_minor":"600","max_additional_hours":4}
        self.assertTrue(callable(getattr(tariff,"extension_quote",None)),"Explicit incremental tariff preview missing")
        q=tariff.extension_quote(approved,base,1,1,START)
        self.assertEqual(q["total_minor"],"3000")
        with self.assertRaises(policy.Conflict): tariff.apply_extension(approved,base,2,q,START)
        with self.assertRaises(policy.Conflict): tariff.apply_extension(approved,base,1,{**q,"additional_minor":"1"},START)
        with self.assertRaises(policy.Conflict): tariff.apply_extension(approved,base,1,q,"2026-12-16T17:02:00Z")
        with self.assertRaises(policy.Conflict): tariff.apply_extension({**approved,"hourly_minor":"700"},base,1,q,START)
        with self.assertRaises(policy.Invalid): tariff.extension_quote(None,base,1,1,START)
        with self.assertRaises(policy.Invalid): tariff.extension_quote(approved,base,1,5,START)
        snapshot=tariff.apply_extension(approved,base,1,q,START)
        with self.assertRaises(policy.Conflict): tariff.extension_quote(approved,snapshot,2,1,START)
