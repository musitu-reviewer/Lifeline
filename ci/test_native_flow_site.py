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
