"""Only synthetic responses. The portable suite never opens a model connection."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agentic_scaffold import local_model as client
from agentic_scaffold.isolation import Unavailable
from agentic_scaffold.model import Rejected, encode, fingerprint


BINDING = {"model": "local:1", "digest": "d" * 64, "path": "code.py"}
JOB = {"path": "code.py", "source": None, "checks_current": False}
REPLY = {"action": "propose", "path": "code.py", "purpose": "Add the function.", "source": "x = 1\n"}
TAGS = {"models": [{"name": "local:1", "digest": BINDING["digest"]}]}
CHAT = {
    "model": "local:1",
    "done": True,
    "done_reason": "stop",
    "message": {"role": "assistant", "content": encode(REPLY)},
}


class LocalModel(unittest.TestCase):
    def test_owner_must_bind_one_editable_module_and_local_model(self):
        def validate(**changes):
            client.validate_binding({**BINDING, **changes}, "implementer", ["code.py", "b.txt"], ["edit"])

        validate()
        for value in (
            {"path": "other.py"}, {"path": "b.txt"}, {"digest": "latest"},
            {"model": "host/model:1"}, {"model": "local:cloud"}, {"model": "local"},
            {"url": "https://example.invalid/"},
        ):
            with self.subTest(value=value), self.assertRaises(Rejected):
                validate(**value)
        with self.assertRaises(Rejected):
            client.validate_binding(BINDING, "verifier", ["code.py"], ["create"])
        with self.assertRaises(Rejected):
            client.validate_binding(BINDING, "implementer", ["code.py"], ["delete"])

    def test_one_stateless_chat_and_a_receipt_without_source_text(self):
        with patch.object(client, "_api", side_effect=[{"version": "1"}, TAGS, CHAT, TAGS]) as api:
            reply, receipt = client.generate(BINDING, JOB)
        self.assertEqual(reply, REPLY)
        self.assertEqual([call.args[0] for call in api.call_args_list],
                         ["/api/version", "/api/tags", "/api/chat", "/api/tags"])
        request = api.call_args_list[2].args[1]
        self.assertNotIn("tools", request)
        self.assertEqual(request["messages"], [
            {"role": "system", "content": client.INSTRUCTIONS},
            {"role": "user", "content": encode(JOB)},
        ])
        self.assertEqual(receipt, {
            "provider": "Ollama", "version": "1", "model": "local:1", "digest": "d" * 64,
            "action": REPLY["action"], "path": REPLY["path"],
            "request": fingerprint(request), "response": fingerprint(REPLY),
        })

    def test_missing_remote_ambiguous_or_replaced_models(self):
        model = TAGS["models"][0]
        for bad in ([], [model, model], [dict(model, digest="e" * 64)],
                    [dict(model, remote_host="elsewhere")], [dict(model, remote_model="other")]):
            with self.subTest(bad=bad):
                with patch.object(client, "_api", side_effect=[{"version": "1"}, {"models": bad}]) as api:
                    with self.assertRaises(Rejected):
                        client.generate(BINDING, JOB)
                    self.assertEqual(api.call_count, 2)
                with patch.object(client, "_api", side_effect=[{"version": "1"}, TAGS, CHAT, {"models": bad}]):
                    with self.assertRaises(Rejected):
                        client.generate(BINDING, JOB)

    def test_invalid_or_interrupted_replies_cannot_supply_authority(self):
        for change in (
            {"done": False}, {"done_reason": "length"}, {"model": "other:1"}, {"message": None},
            {"message": dict(CHAT["message"], role="user")},
            {"message": dict(CHAT["message"], tool_calls=[{"name": "owner"}])},
            {"message": dict(CHAT["message"], content='{"action":"propose","action":"report"}')},
            {"message": dict(CHAT["message"], content="Here is my work: " + encode(REPLY))},
        ):
            with self.subTest(change=change), patch.object(
                client, "_api", side_effect=[{"version": "1"}, TAGS, {**CHAT, **change}, TAGS]
            ), self.assertRaises(Rejected):
                client.generate(BINDING, JOB)
        for change in (
            {"role": "designer"}, {"action": "accept"}, {"path": "other.py"}, {"path": "../x"},
            {"action": "report"}, {"source": ""}, {"source": None}, {"source": "\x00"},
            {"source": "\ud800"},
            {"source": "x" * (client.MAX_SOURCE + 1)}, {"purpose": ""}, {"operations": []},
        ):
            with self.subTest(fields=list(change)), self.assertRaises(Rejected):
                client.validate_reply({**REPLY, **change}, JOB)
        for job in (
            dict(JOB, checks_current=True), dict(JOB, source=REPLY["source"]),
            dict(JOB, failed_candidate={"source": REPLY["source"]}),
        ):
            with self.assertRaises(Rejected):
                client.validate_reply(REPLY, job)
        client.validate_reply(dict(REPLY, action="report", source=""), dict(JOB, checks_current=True))

    def test_no_redirect_retry_or_fallback(self):
        with patch.object(client.http.client, "HTTPConnection") as connect:
            connection = connect.return_value
            response = connection.getresponse.return_value
            response.status = 307
            with self.assertRaises(Unavailable):
                client.generate(BINDING, JOB)
            connect.assert_called_once_with("127.0.0.1", 11434, timeout=5)
            connection.close.assert_called_once()
            response.status, response.length = 200, 0
            response.read.return_value = b"a" * (client.MAX_RESPONSE + 1)
            with self.assertRaisesRegex(Rejected, "Oversized"):
                client._api("/api/chat", JOB)
            response.read.return_value, response.length = b"{}", 7
            with self.assertRaisesRegex(Rejected, "Incomplete"):
                client._api("/api/chat", JOB)
            response.read.side_effect = TimeoutError()
            with self.assertRaises(Unavailable):
                client._api("/api/chat", JOB)
            self.assertEqual(connection.close.call_count, 4)
        with patch.object(client, "_api") as api:
            with self.assertRaises(Rejected):
                client.generate(BINDING, dict(JOB, path="another.py"))
            with self.assertRaises(Rejected):
                client.generate(BINDING, dict(JOB, source="a" * client.MAX_INPUT))
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
