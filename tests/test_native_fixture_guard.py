import importlib.util
import json
import pathlib
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('native_fixture',pathlib.Path(__file__).resolve().parents[1]/'ci/native_fixture.py')
f=importlib.util.module_from_spec(spec);spec.loader.exec_module(f)

class NativeFixtureGuard(unittest.TestCase):
    def test_exact_site_and_integer_opt_in(self):
        with tempfile.TemporaryDirectory() as temp:
            sites=pathlib.Path(temp)
            with self.assertRaises(ValueError): f.config_path(sites)
            site=sites/'lifeline-v4.test';site.mkdir();cfg=site/'site_config.json'
            for value in (True,'1',0):
                cfg.write_text(json.dumps({'lifeline_synthetic_demo':value}))
                with self.assertRaises(ValueError):f.write_config(f.config_path(sites),{'fixture':'test'})
            cfg.write_text(json.dumps({'lifeline_synthetic_demo':1,'existing':'preserve'}))
            f.write_config(f.config_path(sites),{'fixture':'test'})
            self.assertEqual(json.loads(cfg.read_text()),{'lifeline_synthetic_demo':1,'existing':'preserve','fixture':'test'})
            self.assertEqual(cfg.stat().st_mode&0o777,0o600)
    def test_symlink_config_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            sites=pathlib.Path(temp);site=sites/'lifeline-v4.test';site.mkdir()
            other=sites/'other.json';other.write_text('{}');(site/'site_config.json').symlink_to(other)
            with self.assertRaises(ValueError):f.config_path(sites)

    def test_native_fixture_uom_is_created_and_reused_without_bypassing_validation(self):
        from types import SimpleNamespace
        class Native:
            def __init__(self):
                self.docs={}
                self.calls=0
                self.db=SimpleNamespace(exists=lambda kind,name: (kind,name) in self.docs)
            def get_doc(self,*args):
                if len(args)==2:
                    return self.docs[args]
                fields=args[0]
                def insert():
                    self.calls+=1
                    d=SimpleNamespace(name=fields['uom_name'],must_be_whole_number=fields['must_be_whole_number'])
                    self.docs[(fields['doctype'],d.name)]=d
                    return d
                return SimpleNamespace(insert=insert)
        native=Native()
        self.assertEqual(f.ensure_fixture_uom(native),'Nos')
        self.assertEqual(f.ensure_fixture_uom(native),'Nos')
        self.assertEqual(native.calls,1)
        native.docs[('UOM','Nos')].must_be_whole_number=0
        with self.assertRaises(ValueError): f.ensure_fixture_uom(native)
