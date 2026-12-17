import base64,csv,hashlib,io,tempfile,unittest,zipfile
from pathlib import Path
from align_banking_wheel import repack,record_hash

class RouteWheel(unittest.TestCase):
    def test_rebuilt_route_matches_vite_and_other_payload_stays_exact(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); old=root/'erpnext-16.63.0-py3-none-any.whl'; target=root/'new'; target.mkdir()
            route='erpnext/www/banking.html'; record='erpnext-16.63.0.dist-info/RECORD'
            entries={route:b'<script src="/assets/erpnext/banking/assets/index-old.js"></script>', 'erpnext/www/banking.py':b'unchanged', 'erpnext-16.63.0.dist-info/METADATA':b'Name: erpnext\nVersion: 16.63.0\n'}
            rows=[[n,'sha256='+base64.urlsafe_b64encode(hashlib.sha256(v).digest()).decode().rstrip('='),str(len(v))] for n,v in entries.items()]+[[record,'','']]
            buf=io.StringIO(newline='');csv.writer(buf,lineterminator='\n').writerows(rows);entries[record]=buf.getvalue().encode()
            with zipfile.ZipFile(old,'w') as z:
                for n,v in entries.items():z.writestr(n,v)
            fresh=b'<script src="/assets/erpnext/banking/assets/index-new.js"></script>'
            actual=repack(old,target/old.name,fresh)
            with zipfile.ZipFile(actual) as z:
                self.assertEqual(z.read(route),fresh)
                self.assertEqual(z.read('erpnext/www/banking.py'),b'unchanged')
                self.assertEqual(z.read('erpnext-16.63.0.dist-info/METADATA'),entries['erpnext-16.63.0.dist-info/METADATA'])
                self.assertEqual(set(z.namelist()),set(entries))
                updated=dict((r[0],r[1:]) for r in csv.reader(io.StringIO(z.read(record).decode())))
                self.assertEqual(updated[route],[record_hash(fresh),str(len(fresh))])
                for n,v in entries.items():
                    if n not in (route,record):self.assertEqual(updated[n],[record_hash(v),str(len(v))])
