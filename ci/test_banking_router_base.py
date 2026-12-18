"""The final cumulative build must explicitly bind the native banking basename."""
import unittest
from unittest.mock import patch
import ubuntu_node_bench_cumulative_banking_trial as trial

class BankingRouterBase(unittest.TestCase):
    def test_final_build_passes_explicit_router_basename_and_preserves_offline_env(self):
        original={"PATH":"/opt/node/bin","YARN_OFFLINE":"true","PIP_NO_INDEX":"1"}
        with patch.object(trial.original,"env",return_value=original.copy()) as env, patch.object(trial.original,"run") as run:
            self.assertTrue(callable(getattr(trial,"build_banking",None)), "Explicit banking basename build contract absent")
            trial.build_banking()
            env.assert_called_once_with(True)
            run.assert_called_once_with("cumulative-banking-offline-build",["yarn","build"],trial.ROOT,{**original,"VITE_BASE_NAME":"banking"},timeout=900)
            self.assertNotIn("VITE_BASE_NAME",original)

if __name__=="__main__":unittest.main()
