"""Exercise the real writer with a fake provider and the trusted example adapter."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from agentic_scaffold import coding, local_model, managed
from agentic_scaffold.enrollment import prepare
from agentic_scaffold.isolation import Unavailable
from agentic_scaffold.model import Rejected, encode
from agentic_scaffold.reconcile import state
from agentic_scaffold.service import Writer
from test_writer import base_request, change, review, submit


def example(file, view):
    return json.loads(subprocess.check_output(
        [sys.executable, "-I", "-B", ROOT / "examples/greetings" / file],
        input=encode(view), text=True, timeout=10,
    ))


class CodingSessions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.vault = home / "private"
        folder = home / "roles"
        shutil.copytree(ROOT / "examples/greetings", folder)
        self.policy = folder / "agent-policy.json"
        self.config = json.loads(self.policy.read_bytes())
        self.runtime = Mock(identity="fixture")
        self.agent = self.config["workers"]["coder"]["agent"]
        self.config["cases"]["PRIVATE_CASE"] = self.config["cases"].pop("preference storage")
        self.config["editable"].append("other.py")
        self.policy.write_text(encode(self.config))
        task, policy, objects = prepare(self.policy, self.runtime, self.vault)
        self.writer = Writer(self.vault, None, create=task, policy=policy, objects=objects)
        self.addCleanup(self.writer.log.close)
        self.design = example("design.py", {"contracts": {}})
        self.writer.request("designer", {**base_request(self.writer), **self.design})
        self.reply = {"action": "propose", "path": "greetings.py", "purpose": "Implement.",
                      "source": "def enabled(store: dict, server: str) -> bool:\n    return True\n"}
        runtime = patch.object(managed, "Runtime", return_value=self.runtime)
        runtime.start()
        self.addCleanup(runtime.stop)
        self.runtime.message.side_effect = self.adapter

    def adapter(self, program, view, *, files, uid):
        self.assertEqual(program, (ROOT / "examples/greetings/code.py").read_text())
        self.assertEqual(files, {})
        self.assertEqual(uid, self.writer.policy["workers"]["coder"]["uid"])
        self.assertEqual(set(view), {"input", "inventory"})
        return example("code.py", view)

    def api(self, endpoint, body=None):
        if endpoint == "/api/version":
            return {"version": "fake"}
        if endpoint == "/api/tags":
            return {"models": [{"name": self.agent["model"], "digest": self.agent["digest"]}]}
        self.assertEqual(endpoint, "/api/chat")
        self.prompt = json.loads(body["messages"][1]["content"])
        return {
            "model": self.agent["model"], "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": encode(self.reply)},
        }

    def code(self, repair=None):
        with patch.object(local_model, "_api", side_effect=self.api):
            return managed.run(self.writer, None, "coder", intent="code", repair=repair)

    def test_roles_bind_the_model_and_require_owner_approved_contracts(self):
        with patch.object(local_model, "_api") as api:
            with self.assertRaisesRegex(Rejected, "enrolled coding agent"):
                managed.run(self.writer, None, "coder")
            with self.assertRaisesRegex(Rejected, "enrolled coding agent"):
                managed.run(self.writer, None, "builder", intent="code")
            with self.assertRaisesRegex(Rejected, "owner's handoff"):
                managed.run(self.writer, None, "coder", intent="code", input_file=self.policy)
            entry = self.design["entries"][0]
            entry["spec"]["purpose"] = "Changed without owner approval."
            self.writer.request("designer", {**base_request(self.writer), "action": "contract", **entry})
            with self.assertRaisesRegex(Rejected, "owner must approve"):
                managed.run(self.writer, None, "coder", intent="code")
            api.assert_not_called()
        for field, value in (("digest", "a" * 64), ("path", "other.py"), ("model", "new:1")):
            config = json.loads(self.policy.read_bytes())
            config["workers"]["coder"]["agent"][field] = value
            variant = self.policy.parent / "other.json"
            variant.write_text(encode(config))
            with self.subTest(field=field), self.assertRaisesRegex(Rejected, "binding changed"):
                prepare(variant, self.runtime, self.vault, journal=self.writer.log)

    def test_model_scope_adapter_substitution_and_outage_leave_no_revision(self):
        self.reply["path"] = "other.py"  # Editable for this assignment, but not by this model.
        with self.assertRaisesRegex(Rejected, "outside its assignment"):
            self.code()
        self.runtime.message.assert_not_called()
        self.reply["path"] = "greetings.py"

        def substitute(*args, **kwargs):
            proposal = self.adapter(*args, **kwargs)
            proposal["operations"][0]["content"] = "Yg=="
            return proposal

        self.runtime.message.side_effect = substitute
        with self.assertRaisesRegex(Rejected, "changed the model's proposed file"):
            self.code()
        with patch.object(local_model, "_api", side_effect=Unavailable("Disconnected")):
            with self.assertRaises(Unavailable):
                managed.run(self.writer, None, "coder", intent="code")
        report = state(self.writer, full=True)
        self.assertEqual((report["accepted"], report["exported"]), (0, 0))
        self.assertFalse(report["proposals"] or report["unfinished_sessions"] or report["discrepancies"])
        self.assertEqual(sum(e["kind"] == "session failed" for e in report["history"]), 3)

    def test_late_model_response_after_assignment_change(self):
        original = self.api

        def interrupted(endpoint, body=None):
            if endpoint == "/api/chat":
                self.config["task"] = "REASSIGNED"
                self.policy.write_text(encode(self.config))
                with Writer(self.vault, None) as owner:
                    assignment, policy, objects = prepare(
                        self.policy, self.runtime, self.vault, journal=owner.log
                    )
                    owner.assign(assignment, policy, objects, previous=owner.task.task, base=0,
                                 generation=2, reason="Change while the provider is running.")
            return original(endpoint, body)

        self.api = interrupted
        with self.assertRaisesRegex(Rejected, "Stale assignment"):
            self.code()
        self.runtime.message.assert_not_called()
        with Writer(self.vault, None) as owner:
            report = state(owner, full=True)
            self.assertEqual(report["assignment"]["task"], "REASSIGNED")
            self.assertEqual((report["accepted"], report["exported"]), (0, 0))
            self.assertFalse(report["proposals"] or report["discrepancies"] or report["unfinished_sessions"])

    def test_late_adapter_reply_after_contract_change(self):
        def delayed(*args, **kwargs):
            result = self.adapter(*args, **kwargs)
            entry = self.design["entries"][0]
            entry["spec"]["purpose"] = "A different design."
            self.writer.request("designer", {**base_request(self.writer), "action": "contract", **entry})
            return result

        self.runtime.message.side_effect = delayed
        with self.assertRaisesRegex(Rejected, "Stale contract generation"):
            self.code()
        self.assertFalse(self.writer.status()["proposals"])

    def test_failure_handoff_is_scoped_to_checked_source_and_public_step_names(self):
        writer = self.writer
        worker = example("implement.py", {
            "contracts": writer.log.contracts(), "input": {"demonstrate": "false success"},
            "inventory": {},
        })
        proposal = writer.request("builder", {**base_request(writer), **worker})
        with self.assertRaisesRegex(Rejected, "completed independent check"):
            self.code(proposal)
        wrong = submit(writer, change("create", "other.py", b"PRIVATE_SOURCE = 42\n"), actor="builder")
        with self.assertRaisesRegex(Rejected, "one change to the assigned file"):
            self.code(wrong)
        writer.verify = lambda log, record: {
            "contract coverage": {"status": "passed"},
            "PRIVATE_CASE": {
                "status": "failed", "expected": "PRIVATE_ANSWER",
                "steps": {"disable": {"status": "failed", "observed": "PRIVATE_OBSERVATION"},
                          "PRIVATE_STEP": {"status": "failed"}, "reload": {"status": "passed"}},
            },
        }
        review(writer, proposal)
        writer.log.event("report", "builder", 0, finding="PRIVATE_HISTORY")
        result = self.code(proposal)
        self.assertEqual((result["action"], result["result"], result["accepted"]), ("propose", 3, 0))
        self.assertEqual(set(self.prompt), {
            "request", "path", "contracts", "source", "checks_current", "failed_candidate",
        })
        self.assertNotIn("PRIVATE_", encode(self.prompt))
        self.assertNotIn("other.py", encode(self.prompt))
        failure = self.prompt["failed_candidate"]
        self.assertEqual(failure["failed_steps"], ["disable"])
        self.assertEqual(failure["revision"], proposal)
        self.assertIn('return "saved"', failure["source"])
        self.assertIsNone(self.prompt["source"])
        record = writer.log.snapshot(result["result"])
        self.assertEqual(record["actor"], "coder")
        self.assertEqual(writer.log.content(record["tree"]["greetings.py"]["hash"]),
                         self.reply["source"].encode())
        self.assertFalse(record["tree"].get("other.py"))
        self.assertFalse(state(writer, full=True)["discrepancies"])

    def test_report_only_after_acceptance_and_stale_repair(self):
        writer = self.writer
        worker = example("implement.py", {
            "contracts": writer.log.contracts(), "input": None, "inventory": {},
        })
        proposal = writer.request("builder", {**base_request(writer), **worker})
        writer.verify = lambda log, record: {k: {"status": "passed"} for k in writer.task.checks}
        review(writer, proposal)
        with self.assertRaisesRegex(Rejected, "failed check"):
            self.code(proposal)
        review(writer, proposal, "accept")
        with self.assertRaisesRegex(Rejected, "already passed"):
            self.code(proposal)
        with self.assertRaisesRegex(Rejected, "already passed"):
            self.code()
        self.reply.update(action="report", source="", purpose="Checked already.")
        self.assertEqual(self.code()["action"], "report")
        self.assertTrue(self.prompt["checks_current"])
        report = state(writer, full=True)
        self.assertFalse(report["discrepancies"] or report["unfinished_sessions"] or report["proposals"])
        self.assertEqual((report["accepted"], report["exported"]), (proposal, proposal))


if __name__ == "__main__":
    unittest.main()
