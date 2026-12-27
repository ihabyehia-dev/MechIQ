"""Exercise both Ollama JSON boundaries with synthetic transport data."""
import json
import os
import unittest
from unittest.mock import patch

from mechiq.mech_model import ModelError, OllamaProvider


class OllamaJSONContractTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, {"OLLAMA_NO_CLOUD": "1"}):
            self.provider = OllamaProvider("qwen2.5:7b")

    def test_transport_rejects_nonfinite_metadata_and_nonobjects(self):
        with patch("mechiq.mech_model.http.client.HTTPConnection") as factory:
            connection = factory.return_value
            response = connection.getresponse.return_value
            response.status = 200
            for raw in (b'[]', b'null', b'{"models":[],"metric":NaN}',
                        b'{"models":[],"metric":1e999}',
                        b'{"models":[],"models":[]}', b'{"models":[],"metric":Infinity}'):
                with self.subTest(raw=raw), self.assertRaises(ModelError):
                    response.read.return_value = raw
                    self.provider._json("GET", "/api/tags")
            response.read.return_value = b'{"models":[],"metric":1.5}'
            self.assertEqual(self.provider._json("GET", "/api/tags"),
                             {"models": [], "metric": 1.5})
            connection.close.assert_called()

    def test_structured_reply_must_be_a_finite_json_object(self):
        with patch.object(self.provider, "_installed", return_value=True), \
                patch.object(self.provider, "_json") as request:
            for content in ('[]', 'null', '42', '{"facts":[NaN]}',
                            '{"facts":[1e999]}', '{"facts":[],"facts":[]}', 42):
                with self.subTest(content=content), self.assertRaises(ModelError):
                    request.return_value = {"done": True, "message": {"content": content}}
                    self.provider.complete([])
            valid = {"intent": "greeting", "reply": "Hello", "facts": [], "citations": []}
            request.return_value = {"done": True, "done_reason": "stop",
                                    "message": {"content": json.dumps(valid)}}
            self.assertEqual(self.provider.complete([]), valid)

    def test_invalid_outbound_number_never_reaches_transport(self):
        with patch("mechiq.mech_model.http.client.HTTPConnection") as factory:
            with self.assertRaises(ModelError):
                self.provider._json("POST", "/api/chat", {"metric": float("nan")})
            factory.return_value.request.assert_not_called()
            factory.return_value.close.assert_called_once()
