"""Banking wheel/frontend consistency regression."""
import pathlib,tempfile,unittest
try:
    from reconcile_banking_payload import reconcile
except ImportError:
    reconcile=None
class BankingPayload(unittest.TestCase):
    def fixture(self,root,label):
        public=root/'public/banking'
        public.mkdir(parents=True)
        (root/'www').mkdir()
        (public/'assets').mkdir()
        (public/'assets'/('index-'+label+'.js')).write_text('export const entry=1;')
        (public/'assets'/('index-'+label+'.css')).write_text('body{}')
        html='<script type="module" src="/assets/erpnext/banking/assets/index-'+label+'.js"></script><link rel="stylesheet" href="/assets/erpnext/banking/assets/index-'+label+'.css">'
        (public/'index.html').write_text(html)
        (root/'www/banking.html').write_text(html)
        (root/'www/banking.py').write_text('def get_context(context): pass')
    def test_rebuilt_route_replaces_stale_wheel_only(self):
        self.assertTrue(callable(reconcile),'Banking wheel synchronization missing')
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); old=root/'old'; new=root/'new'
            self.fixture(old,'old'); self.fixture(new,'new')
            original=(old/'www/banking.py').read_bytes()
            result=reconcile(old,new)
            self.assertEqual((old/'www/banking.html').read_bytes(),(new/'public/banking/index.html').read_bytes())
            self.assertFalse((old/'public/banking/assets/index-old.js').exists())
            self.assertEqual((old/'public/banking/assets/index-new.js').read_bytes(),(new/'public/banking/assets/index-new.js').read_bytes())
            self.assertEqual((old/'www/banking.py').read_bytes(),original)
            self.assertEqual(result['route_template'],'PASS')
            (new/'www/banking.html').write_text('stale')
            with self.assertRaises(ValueError):reconcile(old,new)
