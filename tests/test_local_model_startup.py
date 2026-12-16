"""Behavioral contract: startup inference is distinct from bounded guest requests."""
import json,unittest
from unittest.mock import patch
from lifeline_hospitality import local_model,policy

class LocalModelStartupTests(unittest.TestCase):
    def response(self,factory,content,status=200):
        conn=factory.return_value
        conn.getresponse.return_value.status=status
        conn.getresponse.return_value.read.return_value=json.dumps({"choices":[{"message":{"content":content}}]}).encode()
        return conn
    def test_startup_requires_real_successful_inference(self):
        with patch.object(local_model.http.client,"HTTPConnection") as factory:
            conn=self.response(factory,'"A"')
            report=local_model.warm_up()
            self.assertEqual(report["startup_inference"],"PASS")
            self.assertGreaterEqual(report["latency_ms"],0)
            factory.assert_called_once_with("127.0.0.1",8088,timeout=30)
            args,kwargs=conn.request.call_args
            self.assertEqual(args,("POST","/v1/chat/completions"))
            self.assertEqual(json.loads(kwargs["body"])["messages"][-1]["content"],"Display the rooms currently free for guests.")
            conn.close.assert_called_once()
    def test_startup_wrong_label_fails_closed(self):
        with patch.object(local_model.http.client,"HTTPConnection") as factory:
            self.response(factory,'"N"')
            with self.assertRaises(policy.Invalid):local_model.warm_up()
    def test_normal_request_remains_bounded(self):
        with patch.object(local_model.http.client,"HTTPConnection") as factory:
            self.response(factory,'"D"')
            self.assertEqual(local_model.select("Which stays are due?"),"stays.list_due")
            factory.assert_called_once_with("127.0.0.1",8088,timeout=5)
