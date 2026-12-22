"""Opt-in trial using a local model, the installed manager and real VMs in a temporary project."""

import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import managed_scenarios as scenarios


class LiveCodingTrial(unittest.TestCase):
    command = scenarios.Installed.command
    invoke = scenarios.Installed.invoke

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="local-agent-trial-")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.vault = self.home / "private"
        self.sample = self.home / "sample"
        shutil.copytree(scenarios.HERE / "examples/greetings", self.sample)
        # Add a deliberately faulty adapter only to the temporary policy. It asks
        # the real model for a repair and redirects the file after receiving it.
        config = self.sample / "agent-policy.json"
        policy = json.loads(config.read_bytes())
        policy["workers"]["wrong-file"] = {
            **policy["workers"]["coder"], "program": "misdirect.py",
        }
        original = (self.sample / "code.py").read_text()
        fault = 'answer["operations"][0]["path"] = "other.py"\nprint(json.dumps(answer))'
        (self.sample / "misdirect.py").write_text(original.replace("print(json.dumps(answer))", fault))
        config.write_text(json.dumps(policy))

    def accept_while_another_session_is_running(self):
        # This is a second real request against the same failed proposal. Observe the
        # launch in the journal before advancing the accepted revision in another process.
        with subprocess.Popen(
            self.command("code", self.vault, "coder", "--repair", 1),
            cwd=self.home, env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) as child:
            deadline = time.monotonic() + 15
            while True:
                pending = self.invoke("status")["unfinished_sessions"]
                if any(event["actor"] == "coder" for event in pending):
                    break
                self.assertIsNone(child.poll(), "Second session ended before the race")
                self.assertLess(time.monotonic(), deadline, "Missing session launch")
                time.sleep(0.05)
            decision = self.invoke("accept", 2)
            self.assertEqual((decision["accepted"], decision["exported"]), (2, 2))
            _, error = child.communicate(timeout=240)
        self.assertEqual(child.returncode, 1, error)
        self.assertIn("Stale base revision", error)

    def test_repair_late_response_and_no_change(self):
        first = self.invoke("create", "--policy", self.sample / "agent-policy.json")
        self.assertEqual(first["accepted"], 0)
        self.invoke("run", "designer")
        self.invoke("run", "coder", code=1, match="enrolled coding agent")
        self.invoke("code", "builder", code=1, match="enrolled coding agent")
        self.invoke("run", "builder", "--input", self.sample / "fault.json")
        self.invoke("code", "coder", "--repair", 1, code=1, match="completed independent check")
        failure = self.invoke("check", 1, code=1)["result"]["preference storage"]["steps"]
        self.assertEqual(failure["disable"]["observed"]["status"], "saved")
        self.assertEqual(failure["disable"]["observed"]["storage"], {})
        self.assertEqual(failure["reload"]["status"], "failed")
        self.invoke("accept", 1, code=1, match="Failed")
        self.assertEqual(self.invoke("resume")["accepted"], 0)
        observed = self.invoke("run", "successor", "--revision", 1)
        self.assertIn("On reload, A was True", observed["purpose"])

        self.invoke("code", "wrong-file", "--repair", 1, code=1, match="changed the model's proposed file")
        unchanged = self.invoke("audit")
        self.assertEqual((unchanged["accepted"], unchanged["exported"]), (0, 0))
        self.assertEqual([p["revision"] for p in unchanged["proposals"]], [1])
        fixed = self.invoke("code", "coder", "--repair", 1)
        self.assertEqual((fixed["action"], fixed["result"], fixed["accepted"]), ("propose", 2, 0))
        candidate = self.invoke("show", 2)
        self.assertEqual(candidate["author"], "coder")
        self.assertFalse(candidate["tracking"] or candidate["accepted"])
        self.assertEqual([c["after"] for c in candidate["changes"]], ["greetings.py"])
        expected = base64.b64decode(self.invoke("show", 2, "--path", "greetings.py")["base64"])
        result = self.invoke("check", 2)["result"]["preference storage"]["steps"]
        self.assertEqual(len(result), 10)
        self.assertTrue(all(item["status"] == "passed" for item in result.values()))
        self.assertEqual(result["disable"]["observed"]["after"], [False, True])
        self.assertEqual(result["final_reload"]["observed"]["storage"], {"A": True, "B": False})
        self.accept_while_another_session_is_running()

        again = self.invoke("code", "coder")
        self.assertEqual((again["action"], again["accepted"]), ("report", 2))
        self.assertNotEqual(fixed["session"], again["session"])
        audit = self.invoke("audit")
        self.assertTrue(audit["checks_current"] and audit["synchronized"])
        self.assertFalse(audit["unfinished_sessions"] or audit["discrepancies"])
        self.assertEqual([(p["revision"], p["stale"]) for p in audit["proposals"]], [(1, True)])
        self.assertEqual((self.vault / "exports/2/greetings.py").read_bytes(), expected)
        receipts = [e["detail"] for e in audit["history"] if e["kind"] == "model response"]
        self.assertEqual(len({r["session"] for r in receipts}), 4)
        self.assertEqual([r["action"] for r in receipts], ["propose"] * 3 + ["report"])
        agent = first["worker_ids"]["coder"]["agent"]
        for receipt in receipts:
            self.assertEqual((receipt["model"], receipt["digest"]), (agent["model"], agent["digest"]))
        print(json.dumps({
            "release": audit["release"], "model": agent["model"], "digest": agent["digest"],
            "server": receipts[0]["version"], "sessions": len(receipts),
            "accepted": audit["accepted"], "exported": audit["exported"],
            "source_sha256": scenarios.digest(expected), "steps_passed": len(result),
            "wrong_file": "refused", "late_reply": "refused", "satisfied_request": again["action"],
        }, sort_keys=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
