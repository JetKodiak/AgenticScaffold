"""Designer-owned bindings, revision invalidation and observed Python definitions."""

from pathlib import Path
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentic_scaffold.model import Rejected, Task
from agentic_scaffold.exercise import ASSIGNMENT, REFERENCE, READ, WRITE, verify_known
from agentic_scaffold.service import Writer
from agentic_scaffold.tracking import observe, relationships
from test_writer import base_request, change, check_bytes, complete, submit, review


TASK = Task(
    "FUNCTIONS",
    "Follow explicit identity changes",
    "designer",
    ("author", "second"),
    "reviewer",
    ("a.py", "b.py", "m", "m/b.py"),
    ("readback",),
)

SPEC = {
    "path": "a.py",
    "name": "first",
    "signature": "(n: int=2) -> int",
    "purpose": "Double an integer",
    "inputs": "Integer n defaults to 2.",
    "outputs": "Integer",
    "errors": "No special handling.",
    "effects": "None",
    "behavior": "Return twice n",
    "examples": ["3 returns 6"],
    "dependencies": [],
    "origin": None,
    "retired": False,
}

INITIAL = b"def first(n: int=2) -> int:\n    return n*2\n"
CHANGED = INITIAL.replace(b"n*2", b"n+n")
RENAMED = CHANGED.replace(b"first", b"double")


class Syntax(unittest.TestCase):
    def test_private_methods_and_nested_functions(self):
        observed, issues = observe(
            "a.py",
            b"""
class Service:
    async def run(self, value: str = 'a', *, n=2) -> str:
        def _local(arg):
            return arg.lower()
        return self._format(_local(value))
    def _format(self, text):
        return text
""",
        )
        self.assertFalse(issues)
        relationships(observed)
        self.assertEqual(
            [f["name"] for f in observed], ["Service.run", "Service.run._local", "Service._format"]
        )
        self.assertEqual(observed[0]["signature"], "async (self, value: str='a', *, n=2) -> str")
        self.assertEqual(observed[2]["callers"], ["Service.run"])
        self.assertEqual(observed[1]["unresolved"], ["arg.lower"])
        self.assertEqual(observed[1]["line"], 4)

    def test_unsupported_or_ambiguous_is_visible(self):
        for code in [
            b"def invalid(",
            b"return 1",
            b"lambda x: x",
            b"exec(source)",
            b"type('A',(),{})",
            b"def a(): pass\ndef a(): pass",
            b"@decorate\ndef a(): pass",
            b"# coding: latin-1\ndef example(): return 'ok'",
            b"\xff",
        ]:
            with self.subTest(source=code):
                self.assertTrue(observe("file.py", code)[1])
        self.assertFalse(observe("file.py", b"compile(data, name, 'exec')")[1])
        self.assertTrue(observe("file.js", b"function a() {}")[1])
        self.assertTrue(observe("file", b"#!/bin/sh\necho text")[1])
        self.assertTrue(observe("library.bin", b"\x7fELF")[1])
        self.assertFalse(observe("module.py", b"# coding: utf-8\n")[1])
        self.assertEqual(observe("photo.png", b"\x00\xff"), ([], []))

    def test_no_declared_role_switch(self):
        for same in ("designer", "DESIGNER", "reviewer", " reviewer "):
            with self.assertRaises(Rejected):
                Task("t", "example", "designer", (same,), "reviewer", ("p",), ("test",))


class FunctionLife(unittest.TestCase):
    # The file readback verifier here isolates registry semantics. The separate
    # preference exercise supplies actual behavioral tests.
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.vault = Path(directory.name).resolve() / "store"
        self.writer = Writer(self.vault, check_bytes, create=TASK)
        self.addCleanup(self.writer.log.close)

    def design(self, fid="times", spec=SPEC, actor="designer"):
        return self.writer.request(
            actor, {**base_request(self.writer), "action": "contract", "fid": fid, "spec": spec}
        )

    def test_rename_move_retire_and_reuse(self):
        self.design()
        first = complete(self.writer, change("create", "a.py", INITIAL))
        modified = complete(self.writer, change("edit", "a.py", CHANGED))
        self.design(spec={**SPEC, "name": "double"})
        renamed = complete(self.writer, change("edit", "a.py", RENAMED))
        self.design(spec={**SPEC, "name": "double", "path": "b.py"})
        file_renamed = complete(self.writer, change("rename", "a.py", destination="b.py"))
        moved_spec = {**SPEC, "name": "double", "path": "m/b.py"}
        self.design(spec=moved_spec)
        moved = complete(
            self.writer,
            change("mkdir", "m", examined=["b.py"]),
            change("move", "b.py", destination="m/b.py"),
        )
        rows = [
            self.writer.log.snapshot(index)["functions"][0]
            for index in (first, modified, renamed, file_renamed, moved)
        ]
        self.assertEqual({f["fid"] for f in rows}, {"times"})
        self.assertEqual(len({f["file_id"] for f in rows}), 1)
        self.assertEqual([f["contract_revision"] for f in rows], [1, 1, 2, 3, 4])
        self.assertNotEqual(rows[0]["implementation"], rows[1]["implementation"])
        self.design(spec={**moved_spec, "retired": True})
        complete(self.writer, change("edit", "m/b.py", b"# retired\n"))
        self.assertFalse(self.writer.status()["functions"])
        with self.assertRaisesRegex(Rejected, "Retired"):
            self.design(spec=moved_spec)
        self.design("distinct", moved_spec)
        complete(self.writer, change("edit", "m/b.py", RENAMED))
        self.assertEqual(self.writer.status()["functions"][0]["fid"], "distinct")
        self.assertEqual(self.writer.log.snapshot(first)["functions"][0]["fid"], "times")

    def test_contract_only_invalidates_caller(self):
        self.design()
        self.design("caller", {**SPEC, "name": "caller", "signature": "()", "dependencies": ["first"]})
        complete(self.writer, change("create", "a.py", INITIAL + b"def caller(): return first()\n"))
        prior = self.writer.status()
        self.assertEqual(prior["functions"][0]["callers"], ["caller"])
        self.design(spec={**SPEC, "examples": ["0 returns 0", "1 returns 2"]})
        self.assertTrue(self.writer.status()["issues"])
        proposed = submit(self.writer)
        with self.assertRaisesRegex(Rejected, "Missing verification"):
            review(self.writer, proposed, "accept")
        review(self.writer, proposed)
        review(self.writer, proposed, "accept")
        self.assertFalse(self.writer.status()["issues"])
        self.assertEqual(self.writer.status()["inventory"], prior["inventory"])
        self.assertEqual(self.writer.status()["functions"][0]["contract_revision"], 2)

    def test_late_amendment_requires_fresh_check(self):
        self.design()
        candidate = submit(self.writer, change("create", "a.py", INITIAL))
        review(self.writer, candidate)
        with self.assertRaisesRegex(Rejected, "not allowed"):
            self.design(actor="author")
        with self.assertRaisesRegex(Rejected, "Ambiguous"):
            self.design("duplicate")
        self.design(spec={**SPEC, "examples": ["2 returns 4"]})
        with self.assertRaisesRegex(Rejected, "old contracts"):
            review(self.writer, candidate, "accept")
        self.assertTrue(self.writer.status()["proposals"][0]["stale"])
        self.assertEqual(self.writer.status()["accepted"], 0)

    def test_disagreements_block_acceptance_and_remain_visible(self):
        self.design()
        bad = [
            (INITIAL.replace(b"=2", b"=0"), "signature"),
            (INITIAL + b"def helper(): pass", "missing contract"),
            (b"def first(", "Analysis failed"),
            (b"", "missing implementation"),
            (INITIAL + b"thing=lambda v: v", "anonymous function"),
        ]
        for code, issue in bad:
            proposal = submit(self.writer, change("create", "a.py", code))
            findings = review(self.writer, proposal)
            self.assertIn(issue, str(findings))
            with self.assertRaisesRegex(Rejected, "tracking"):
                review(self.writer, proposal, "accept")
            self.assertEqual(
                self.writer.log.content(self.writer.log.snapshot(proposal)["tree"]["a.py"]["hash"]), code
            )
        self.assertEqual(len(self.writer.status()["proposals"]), len(bad))

    def test_changed_registry_blocks_acceptance(self):
        self.design()
        proposal = submit(self.writer, change("create", "a.py", INITIAL))
        review(self.writer, proposal)
        # Controlled, trusted corruption fixture. Only this temporary DB is modified.
        self.writer.log.db.execute("DROP TRIGGER immutable_revisions_UPDATE")
        self.writer.log.db.execute("UPDATE revisions SET functions='[]' WHERE id=?", (proposal,))
        with self.assertRaisesRegex(Rejected, "fingerprint"):
            review(self.writer, proposal, "accept")
        self.assertEqual(self.writer.log.get("accepted"), 0)

    def test_designer_change_cannot_silently_reuse_old_behavioral_tests(self):
        with Writer(self.vault.parent / "contract-change", verify_known, create=ASSIGNMENT) as writer:
            for fid, spec in (("read", READ), ("write", {**WRITE, "behavior": "A member may write."})):
                writer.request(
                    ASSIGNMENT.designer,
                    {**base_request(writer), "action": "contract", "fid": fid, "spec": spec},
                )
            number = submit(
                writer, change("create", "greetings.py", REFERENCE.encode()), actor="builder"
            )
            request = {**base_request(writer), "revision": number}
            findings = writer.request(ASSIGNMENT.verifier, {**request, "action": "check"})
            self.assertEqual(findings["contract coverage"]["status"], "unavailable")
            with self.assertRaisesRegex(Rejected, "unavailable"):
                writer.request(ASSIGNMENT.verifier, {**request, "action": "accept"})
            self.assertEqual(writer.status()["accepted"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
