"""Synthetic native Flow API contract tests. No network, real tenant or secret."""
import unittest
try:
    import native_flow_site as probe
except ImportError:
    probe=None

class FlowSiteContract(unittest.TestCase):
    def test_restricted_native_config(self):
        self.assertIsNotNone(probe,'Native Flow site contract absent')
        config=dict(model='openai/lifeline-local',api_base='http://127.0.0.1:8088/v1',
            tools=[],client_tools=[],extension_tools=[],subagents=[],skills_enabled=False,
            user_context={'site':probe.SITE_A,'user':probe.ACTOR,'session':'fixture'})
        self.assertTrue(probe.check_config(config,probe.SITE_A,probe.ACTOR,'fixture'))
        for change in (dict(tools=['read']),dict(client_tools=[{'name':'write'}]),
                dict(extension_tools=['extension']),dict(subagents=[{}]),dict(skills_enabled=True),
                dict(api_base='https://example.test/v1'),dict(user_context={'site':probe.SITE_B,'user':probe.ACTOR,'session':'fixture'})):
            with self.subTest(change=change),self.assertRaises(ValueError):
                probe.check_config(dict(config,**change),probe.SITE_A,probe.ACTOR,'fixture')

    def test_native_evidence_rejects_unauthenticated_or_unsafe_scope(self):
        from verify_native_flow_site import check
        app,model='sha256:'+'a'*64,'sha256:'+'b'*64
        identity=dict(classification='SCOPED_EXACT_PAIR_NATIVE_FLOW_NOT_RELEASE',app_image_id=app,model_image_id=model,app_network='none',model_network='none',runtime_packages_reinstalled=False,release_authorized=False)
        report=dict(classification='SCOPED_NATIVE_FRAPPE_FLOW_SITE_QUALIFICATION_NOT_RELEASE',release_authorized=False,
            **{k:'PASS' for k in ('native_http_authentication','server_authoritative_tenants','two_native_sites','native_lifeline_site','peer_frappe_erpnext_site','actual_local_model','native_session_owner','restart_session_persistence','post_restart_turn','tenant_delete_isolation')},
            anonymous_denied=True,wrong_site_credential_denied=True,same_site_other_user_denied=True,cross_site_session_denied=True,
            tools_enabled=0,tools_executed=0,financial_mutations=0,financial_fixture='COMMITTED_NATIVE_PAYMENT',financial_snapshot_before_sha256='a'*64,financial_snapshot_after_sha256='a'*64,external_network=False,scheduler_integration='NOT_RUN')
        self.assertEqual(check(identity,report,app,model),report)
        for change in (dict(native_http_authentication='NOT_RUN'),dict(cross_site_session_denied=False),dict(tools_executed=1),dict(financial_mutations=1),dict(financial_fixture='NOT_RUN'),dict(financial_snapshot_after_sha256='b'*64),dict(actual_local_model='MOCK'),dict(release_authorized=True)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                check(identity,dict(report,**change),app,model)
        with self.assertRaises(ValueError):
            check(dict(identity,app_image_id=model),report,app,model)

    def test_financial_snapshot_detects_equal_count_value_change(self):
        from unittest.mock import patch
        from contextlib import contextmanager
        import copy
        class DB:
            def exists(self,doctype,name): return name in probe.FINANCE
            def count(self,name): return len(rows.get(name,[]))
        class Frappe:
            db=DB()
            def get_all(self,doctype,**kwargs):
                return copy.deepcopy(rows.get(doctype,[]))
        rows={'Payment Entry':[{'name':'synthetic-1','paid_amount':'15.00'}],
              'GL Entry':[{'name':'synthetic-gl','debit':'15.00','credit':'0.00'}]}
        @contextmanager
        def fixture(site): yield Frappe()
        with patch.object(probe,'native',fixture):
            first=probe.snapshot(probe.SITE_A)
            rows['Payment Entry'][0]['paid_amount']='16.00'
            second=probe.snapshot(probe.SITE_A)
            self.assertNotEqual(first,second,'Equal-count financial mutation escaped snapshot')
            rows['Payment Entry'][0]['paid_amount']='15.00'
            self.assertEqual(first,probe.snapshot(probe.SITE_A))

    def test_report_channel_is_independent_of_dependency_stdout(self):
        import contextlib, io, json, pathlib, tempfile
        from unittest.mock import patch
        self.assertTrue(callable(getattr(probe,'write_report',None)), 'Dedicated evidence channel missing')
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/'native-flow-site.json'
            payload={'classification':'SCOPED_NATIVE_FRAPPE_FLOW_SITE_QUALIFICATION_NOT_RELEASE','release_authorized':False}
            def run():
                print('Provider diagnostic (not JSON)')
                return payload
            with patch.object(probe,'main',run),contextlib.redirect_stdout(io.StringIO()):
                probe.write_report(path)
            self.assertEqual(json.loads(path.read_text()),payload)
            with self.assertRaises(FileExistsError): probe.write_report(path)
            path.unlink()
            with patch.object(probe,'main',side_effect=ValueError('fixture failed')):
                with self.assertRaises(ValueError): probe.write_report(path)
            self.assertFalse(path.exists())
