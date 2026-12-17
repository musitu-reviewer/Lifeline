"""Prove the generated route and emitted assets replace the stale wheel copies."""
import hashlib, pathlib, tempfile, unittest, zipfile
try:
    from reconcile_banking_wheel import synchronize
except ImportError:
    synchronize=None

class BankingWheel(unittest.TestCase):
    def test_exact_generated_route_replaces_stale_packaged_entry(self):
        self.assertTrue(callable(synchronize),'Banking wheel/source synchronization missing')
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            src=root/'source'; installed=root/'unpacked'
            for base in (src,installed):
                (base/'public/banking/assets').mkdir(parents=True)
                (base/'www').mkdir()
                (base/'www/banking.py').write_text('unchanged backend')
            prefix='/assets/erpnext/banking/assets/'
            def entry(name): return ('<script type="module" src="'+prefix+name+'.js"></script><link rel="stylesheet" href="'+prefix+name+'.css">').encode()
            for base,name in ((src,'index-new'),(installed,'index-old')):
                (base/'public/banking/index.html').write_bytes(entry(name))
                (base/'www/banking.html').write_bytes(entry(name))
                (base/'public/banking/assets'/f'{name}.js').write_bytes(b'code')
                (base/'public/banking/assets'/f'{name}.css').write_bytes(b'css')
            expected=hashlib.sha256(entry('index-new')).hexdigest()
            result=synchronize(installed,src,expected)
            self.assertEqual((installed/'www/banking.html').read_bytes(),entry('index-new'))
            self.assertEqual((installed/'public/banking/index.html').read_bytes(),entry('index-new'))
            self.assertFalse((installed/'public/banking/assets/index-old.js').exists())
            self.assertEqual((installed/'public/banking/assets/index-new.js').read_bytes(),b'code')
            self.assertEqual((installed/'www/banking.py').read_text(),'unchanged backend')
            self.assertEqual(result['entry_sha256'],expected)
            (src/'www/banking.html').write_bytes(entry('index-old'))
            with self.assertRaises(ValueError): synchronize(installed,src,expected)
