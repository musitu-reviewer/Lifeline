"""Filesystem regression for the actual synthetic native print execution context."""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ci"))
from native_financial_renderer_trial import native_print_workdir


class NativePrintWorkdirTest(unittest.TestCase):
    def exercise(self, separate_root, abort):
        original=pathlib.Path.cwd()
        with tempfile.TemporaryDirectory() as work:
            bench=pathlib.Path(work)
            sites=bench/"sites"
            sites.mkdir()
            native=sites/"assets"
            native.mkdir()
            source=bench/"assets" if separate_root else native
            source.mkdir(exist_ok=True)
            expected={"print.bundle.css":"/assets/frappe/dist/css/print.bundle.css"}
            (source/"assets.json").write_text(json.dumps(expected))
            if separate_root:
                (native/"original-marker").write_text("preserve")
            def run():
                with native_print_workdir(sites) as assets:
                    self.assertEqual(pathlib.Path.cwd(),sites)
                    self.assertEqual(json.loads(pathlib.Path("assets/assets.json").read_text()),expected)
                    self.assertEqual(assets,source)
                    if abort:
                        raise RuntimeError("intentional probe failure")
            if abort:
                with self.assertRaisesRegex(RuntimeError,"intentional probe failure"):
                    run()
            else:
                run()
            self.assertEqual(pathlib.Path.cwd(),original)
            self.assertTrue(native.is_dir())
            self.assertFalse(native.is_symlink())
            self.assertFalse((sites/".renderer-original-assets").exists())
            if separate_root:
                self.assertEqual((native/"original-marker").read_text(),"preserve")

    def test_publisher_assets_and_original_context_preserved(self):
        self.exercise(True,False)

    def test_combined_sites_assets_and_original_context_preserved(self):
        self.exercise(False,False)

    def test_context_and_asset_path_restored_after_failure(self):
        self.exercise(True,True)


if __name__=="__main__":
    unittest.main()
