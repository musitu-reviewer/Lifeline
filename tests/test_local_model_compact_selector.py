"""Exercise the actual selector at its bounded loopback HTTP boundary."""
import json,unittest
from unittest.mock import patch
from lifeline_hospitality import local_model,policy

class LocalCompactSelectorTests(unittest.TestCase):
    def invoke(self,text,content):
        with patch.object(local_model.http.client,"HTTPConnection") as factory:
            conn=factory.return_value
            response=conn.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps({"choices":[{"message":{"content":content}}]}).encode()
            result=local_model.select(text)
            factory.assert_called_once_with("127.0.0.1",8088,timeout=5)
            conn.close.assert_called_once()
            args,kwargs=conn.request.call_args
            self.assertEqual(args,("POST","/v1/chat/completions"))
            body=json.loads(kwargs["body"])
            self.assertLessEqual(body["max_tokens"],8)
            self.assertEqual(body["response_format"]["schema"]["enum"],["A","D","N"])
            self.assertEqual(body["messages"][-1]["content"],text)
            return result
    def test_read_only_labels(self):
        self.assertEqual(self.invoke("Which rooms are available?",'"A"'),"rooms.list_available")
        self.assertEqual(self.invoke("Which rooms are overdue?",'"D"'),"stays.list_due")
    def test_abstention(self):
        self.assertIsNone(self.invoke("Cancel the invoice",'"N"'))
    def test_malformed_model_response_fails_closed(self):
        with patch.object(local_model.http.client,"HTTPConnection") as factory:
            response=factory.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=b'{"choices":[{"message":{"content":"{\\\"tool\\\":\\\"refund\\\"}"}}]}'
            self.assertIsNone(local_model.select("Please refund"))

    def test_scope_guard_denies_write_and_forecast_even_if_model_selects_read(self):
        for utterance,raw in (
            ("Please cancel the active booking",'"D"'),
            ("List the vacant rooms and reserve one",'"A"'),
            ("Could you check out the guest?",'"D"'),
            ("Show overdue stays and check those guests out",'"D"'),
            ("Which rooms will be available tomorrow?",'"A"'),
        ):
            with self.subTest(utterance=utterance):
                self.assertIsNone(self.invoke(utterance,raw))
    def test_read_only_context_is_not_a_mutation(self):
        self.assertEqual(self.invoke("Which rooms are ready for check-in?",'"A"'),"rooms.list_available")
        self.assertEqual(self.invoke("List stays beyond their checkout deadline",'"D"'),"stays.list_due")
