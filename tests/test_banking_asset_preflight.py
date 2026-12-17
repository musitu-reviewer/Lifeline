import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'ci'))
from banking_asset_preflight import failed_assets

class BankingAssetDiagnostics(unittest.TestCase):
    def test_exact_static_failures_only(self):
        rows=[{'path':'/assets/erpnext/banking/assets/index-abc.js','status':404},
              {'path':'/assets/erpnext/banking/assets/chunk-xyz.css','status':500},
              {'path':'/assets/erpnext/banking/assets/ok.js','status':200},
              {'path':'/api/method/frappe.auth.get_logged_user','status':403},
              {'path':'/assets/erpnext/banking/assets/file.js?token=synthetic','status':404}]
        self.assertEqual(failed_assets(rows),[{'path':'/assets/erpnext/banking/assets/chunk-xyz.css','status':500},{'path':'/assets/erpnext/banking/assets/index-abc.js','status':404}])
    def test_reject_ambiguous_paths(self):
        paths=['/assets/erpnext/banking/../private.js','/assets/erpnext/banking/%2e%2e/file.js','/assets/erpnext/banking/assets/a.js#x','https://example.test/assets/erpnext/banking/a.js','/assets/erpnext/banking/assets/a.json']
        self.assertEqual(failed_assets([{'path':p,'status':404} for p in paths]),[])
    def test_bound_and_deduplicate(self):
        p='/assets/erpnext/banking/assets/a.js'
        self.assertEqual(failed_assets([{'path':p,'status':404}]*100),[{'path':p,'status':404}])
        with self.assertRaises(ValueError): failed_assets([{'path':p,'status':404}]*1025)

    def test_entry_assets_require_exact_local_files(self):
        import tempfile
        from banking_asset_preflight import entry_assets
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            (root/'assets').mkdir()
            (root/'assets/main.js').write_text('export const value = 1;')
            (root/'assets/main.css').write_text('body { color: black; }')
            (root/'index.html').write_text('<script type="module" src="/assets/erpnext/banking/assets/main.js"></script><link rel="stylesheet" href="/assets/erpnext/banking/assets/main.css">')
            report=entry_assets(root)
            self.assertEqual([x['path'] for x in report],['/assets/erpnext/banking/assets/main.css','/assets/erpnext/banking/assets/main.js'])
            self.assertTrue(all(len(x['sha256'])==64 and x['bytes']>0 for x in report))
            (root/'assets/main.js').unlink()
            with self.assertRaises(ValueError): entry_assets(root)

    def test_reject_escaped_or_external_module(self):
        import tempfile
        from banking_asset_preflight import entry_assets
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            for path in ('https://example.test/a.js','/assets/erpnext/banking/../main.js','/assets/erpnext/banking/a.js?x=y'):
                (root/'index.html').write_text(f'<script type="module" src="{path}"></script>')
                with self.subTest(path=path),self.assertRaises(ValueError): entry_assets(root)

    def test_inventory_includes_emitted_lazy_chunk(self):
        import tempfile
        from banking_asset_preflight import entry_assets
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            (root/'assets').mkdir()
            (root/'index.html').write_text('<script type="module" src="/assets/erpnext/banking/assets/main.js"></script>')
            (root/'assets/main.js').write_text('import("./lazy.js")')
            (root/'assets/lazy.js').write_text('export const value = 1')
            (root/'assets/lazy.css').write_text('body {}')
            self.assertEqual([r['path'] for r in entry_assets(root)], ['/assets/erpnext/banking/assets/lazy.css','/assets/erpnext/banking/assets/lazy.js','/assets/erpnext/banking/assets/main.js'])

    def test_empty_emitted_chunk_denied(self):
        import tempfile
        from banking_asset_preflight import entry_assets
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            (root/'assets').mkdir()
            (root/'index.html').write_text('<script type="module" src="/assets/erpnext/banking/assets/main.js"></script>')
            (root/'assets/main.js').write_text('import("./lazy.js")')
            (root/'assets/lazy.js').touch()
            with self.assertRaises(ValueError):
                entry_assets(root)
