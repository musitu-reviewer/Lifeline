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
