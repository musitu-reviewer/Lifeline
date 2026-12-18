"""Verify explicit dependency substitution, not suppression of scanner findings."""
import unittest
try:
    from retire_orjson import replace_requirement
except ImportError:
    replace_requirement=None

class Retirement(unittest.TestCase):
    def test_only_named_dependency_is_replaced(self):
        self.assertTrue(callable(replace_requirement),"Replacement absent")
        before=b"Metadata-Version: 2.4\nName: frappe\nVersion: 16.65.0+lifeline.pdf2\nRequires-Dist: orjson~=3.11.9\nRequires-Dist: requests>=2\n\nDescription orjson remains documented.\n"
        expected=before.replace(b"Requires-Dist: orjson~=3.11.9",b"Requires-Dist: meteorjson[orjson]==3.13.0")
        self.assertEqual(replace_requirement(before),expected)
    def test_missing_duplicate_or_marker_is_denied(self):
        self.assertTrue(callable(replace_requirement),"Replacement absent")
        for data in (b"Name: frappe\n\n",b"Requires-Dist: orjson\nRequires-Dist: orjson\n\n",b'Requires-Dist: orjson; extra == "test"\n\n'):
            with self.subTest(data=data),self.assertRaises(ValueError):
                replace_requirement(data)

if __name__=="__main__":unittest.main()
