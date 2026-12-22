"""Failures at the owner boundary, including real process interruption. No VM required."""

import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from agentic_scaffold.enrollment import external_location, observe_source, prepare
from agentic_scaffold.managed import bind, handoff
from agentic_scaffold.model import Rejected, digest, fingerprint
from agentic_scaffold.reconcile import registry, state
from agentic_scaffold.service import Writer
from agentic_scaffold.verification import coverage, replacement, validate_cases
from agentic_scaffold.vm import parse_json, read_owned
from test_writer import TASK, base_request, change, check_bytes, review, submit


class Evidence(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.storage = Path(temporary.name).resolve() / "vault"
        self.writer = Writer(self.storage, check_bytes, create=TASK)
        self.addCleanup(self.writer.log.close)

    def test_concurrent_check_does_not_block_a_winner_or_approve_stale_evidence(self):
        delayed = submit(self.writer, change("create", "a", b"delayed"))
        winner = submit(self.writer, change("create", "a", b"winner"), actor="second")
        review(self.writer, delayed)

        def verify(log, record):
            with Writer(self.storage, check_bytes) as other:
                with self.assertRaisesRegex(Rejected, "Unfinished"):
                    review(other, delayed, "accept")
                review(other, winner)
                review(other, winner, "accept")
            return check_bytes(log, record)

        self.writer.verify = verify
        with self.assertRaisesRegex(Rejected, "Stale base"):
            review(self.writer, delayed)
        status = self.writer.status()
        self.assertEqual(status["accepted"], winner)
        self.assertTrue(status["proposals"][0]["stale"])
        self.assertEqual(len(status["proposals"][0]["checks"]), 2)
        self.assertEqual(self.writer.log.unfinished(delayed), [])
        self.assertTrue(
            any(e["kind"] == "checked" and e["detail"].get("stale") for e in status["history"])
        )

    def test_killed_verifier_does_not_erase_an_attempt(self):
        number = submit(self.writer, change("create", "a", b"first"))
        review(self.writer, number)
        code = """
from pathlib import Path
import os, sys
sys.path[:0] = sys.argv[1:3]
from test_writer import Writer, review, check_bytes
def stop(stage):
    if stage == "checking":
        os._exit(77)
with Writer(Path(sys.argv[3]), check_bytes, checkpoint=stop) as writer:
    review(writer, 1)
"""
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-c", code, ROOT / "src", ROOT / "tests", self.storage],
            timeout=10,
        )
        self.assertEqual(child.returncode, 77)
        self.assertEqual(len(self.writer.status()["proposals"][0]["unfinished_checks"]), 1)
        with self.assertRaisesRegex(Rejected, "Unfinished"):
            review(self.writer, number, "accept")
        other = submit(self.writer, change("create", "a", b"first"))
        review(self.writer, other)
        self.assertEqual(review(self.writer, other, "accept"), other)

    def test_modified_results_block_acceptance(self):
        number = submit(self.writer, change("create", "a", b"first"))
        review(self.writer, number)
        conn = self.writer.log.db
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("UPDATE evidence SET results='{}'")
        conn.execute("DROP TRIGGER immutable_evidence_UPDATE")
        forged = {"readback": {"status": "passed", "note": "changed"}}
        conn.execute("UPDATE evidence SET results=?", (json.dumps(forged),))
        with self.assertRaisesRegex(Rejected, "receipt"):
            review(self.writer, number, "accept")
        self.assertEqual(self.writer.log.get("accepted"), 0)

    def test_unrelated_file_check_cannot_approve_an_edit(self):
        proposed = submit(self.writer, change("create", "a", b"note"))
        record = self.writer.log.snapshot(proposed)
        policy = {"contracts": {}, "cases": {"b": {"kind": "file", "path": "b", "expect": "absent"}}}
        report = coverage(self.writer.log, record, policy)
        self.assertEqual(report["unchecked_files"], ["a"])
        self.assertEqual(report["status"], "failed")

    def test_upgrade_requires_one_exact_change(self):
        number = submit(self.writer, change("create", "a", b"old\nlocal\n"))
        review(self.writer, number)
        review(self.writer, number, "accept")
        case = {"kind": "replacement", "path": "a", "before": "old", "after": "new"}
        for updated, verdict in ((b"new\nlocal\n", "passed"), (b"new\n", "failed")):
            proposal = submit(self.writer, change("edit", "a", updated))
            report = replacement(self.writer.log, self.writer.log.snapshot(proposal), case)
            self.assertEqual(report["status"], verdict)


class Boundaries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "plain"
        self.project.mkdir()
        self.vault = self.root / "vault"
        self.runtime = SimpleNamespace(identity="unit-test-only")
        self.policy = self.root / "policy.json"
        workers = {}
        for name, role in (("design", "designer"), ("build", "implementer"), ("verify", "verifier")):
            workers[name] = {"role": role, "program": name + ".py"}
            (self.root / (name + ".py")).write_text(
                f"raise SystemExit('{name} must not execute on host')"
            )
        self.config = {
            "task": "IMPORT",
            "request": "Read the original note.",
            "workers": workers,
            "editable": ["note"],
            "designable": [],
            "operations": ["edit"],
            "contracts": {},
            "cases": {"read": {"kind": "file", "path": "note", "expect": digest(b"content")}},
        }
        self.policy.write_text(json.dumps(self.config))
        (self.project / "note").write_bytes(b"content")

    def project_writer(self):
        observation, data = observe_source(self.project)
        task, policy, programs = prepare(
            self.policy, self.runtime, self.vault, source=self.project, observation=observation
        )
        writer = Writer(
            self.vault,
            None,
            create=task,
            policy=policy,
            objects={**data, **programs},
            observation=observation,
        )
        self.addCleanup(writer.log.close)
        return writer

    def test_no_silent_approval_or_host_writes(self):
        writer = self.project_writer()
        report = state(writer, full=True)
        self.assertEqual(report["inventory"], {})
        self.assertFalse(report["checks_current"])
        self.assertEqual(report["observation"]["validation"], "unverified")
        self.assertIsNone(report["observation"]["tree"]["note"]["purpose"])
        proposal = {**base_request(writer), "action": "propose", "operations": []}
        for invalid in ({}, {"note": ""}, {"note": "review", "extra": "no"}):
            with self.assertRaises(Rejected):
                writer.request("build", {**proposal, "adopt": invalid})
        number = writer.request("build", {**proposal, "adopt": {"note": "Read the existing note."}})
        result = writer.request(
            "verify", {**base_request(writer), "action": "check", "revision": number}
        )
        self.assertEqual(result["runner"]["status"], "unavailable")
        with self.assertRaises(Rejected):
            writer.request("verify", {**base_request(writer), "action": "accept", "revision": number})
        package, files = handoff(writer, "build", "review", number, None)
        self.assertEqual(set(files), {"note"})
        self.assertNotIn(str(self.project), json.dumps(package))
        self.assertNotIn("cases", package)
        self.assertNotIn("detail", package["proposals"][0]["checks"][0]["runner"])
        self.assertEqual((self.project / "note").read_bytes(), b"content")

    def test_unsupported_import_is_visible_and_unapproved(self):
        (self.project / "code.js").write_text("function start() {}")
        writer = self.project_writer()
        self.assertIn("Unsupported source language", str(writer.observation()["issues"]))
        self.assertFalse(writer.status()["inventory"])

    def test_unsafe_imports_and_owner_paths_are_refused(self):
        for name in (".env", ".env.secret", ".aws", "settings.pem", "private.sqlite3", ".gitmodules"):
            with self.subTest(name=name):
                blocked = self.project / name
                blocked.write_text("private")
                with self.assertRaises(Rejected):
                    observe_source(self.project)
                blocked.unlink()
        link = self.project / "redirect"
        link.symlink_to(self.policy)
        with self.assertRaises(Rejected):
            observe_source(self.project)
        with self.assertRaises(Rejected):
            read_owned(link, 100000)
        link.unlink()
        link.hardlink_to(self.policy)
        with self.assertRaises(Rejected):
            observe_source(self.project)
        link.unlink()
        (self.project / ".git").mkdir()
        with self.assertRaises(Rejected):
            external_location(self.project / "registry")
        with self.assertRaises(Rejected):
            prepare(self.policy, self.runtime, self.vault, source=self.root)

    def test_binding_and_json_fail_closed(self):
        frame = {"base": 2, "task": "T", "generation": 4, "intent": "check", "view_revision": 9}
        reply = {"action": "check", "purpose": "Check.", "revision": 9}
        self.assertEqual(bind(frame, reply)["generation"], 4)
        for item in (
            {"actor": "verify"},
            {"role": "verifier"},
            {"base": 2},
            {"revision": 8},
            {"action": "accept"},
            {"results": {}},
            {"task": "T"},
            {"worker": "build"},
        ):
            with self.assertRaises(Rejected):
                bind(frame, {**reply, **item})
        with self.assertRaises(Rejected):
            bind({**frame, "intent": "review"}, {"action": "propose"})
        for raw in ('{"role": "a", "role": "b"}', "[NaN]", "[Infinity]", "[1e500]", "[", "true false"):
            with self.assertRaises(Rejected):
                parse_json(raw)

    def test_unverifiable_cases_are_rejected(self):
        for case in (
            {"kind": "file", "path": "x", "expect": "any"},
            {"kind": "unittest", "directory": "tests", "tests": [], "covers": []},
            {"kind": "preferences", "covers": ["unassigned"]},
            {"kind": "project", "count": 0, "covers": []},
            {"kind": "shell", "path": "myfile.sh"},
        ):
            with self.assertRaises(Rejected):
                validate_cases({}, {"check": case})

    def test_assignment_changes_invalidate_open_sessions(self):
        writer = self.project_writer()
        stale = Writer(self.vault, None)
        self.addCleanup(stale.log.close)
        config = {**self.config, "task": "NEXT"}
        self.policy.write_text(json.dumps(config))
        task, policy, objects = prepare(self.policy, self.runtime, self.vault, journal=writer.log)
        writer.assign(task, policy, objects, previous="IMPORT", base=0, generation=0, reason="Recheck.")
        with self.assertRaisesRegex(Rejected, "Stale assignment"):
            stale.request("build", {**base_request(stale), "action": "report"})
        self.assertEqual(writer.task.authority, fingerprint(policy))
        writer.log.put("generation", 5)
        with self.assertRaisesRegex(Rejected, "Stale generation"):
            registry(writer)
