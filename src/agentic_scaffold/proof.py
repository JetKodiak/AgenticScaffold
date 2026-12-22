"""Owner-run access demonstration on synthetic data. No external project arguments."""

import base64
from pathlib import Path
import tempfile

from .access import probe
from .model import Task, require
from .service import Writer
from .sessions import BoundClient, expect_denial


def content(data):
    return base64.b64encode(data).decode("ascii")


def result(ok, **details):
    return {"status": "passed" if ok else "failed", **details}


def access_proof():
    controls = probe()
    policy = Task(
        "EDIT-1",
        "Change the note to 'reviewed' once.",
        "designer",
        ("author", "second-author"),
        "reviewer",
        ("note.txt",),
        ("expected content",),
    )

    def verify(log, record):
        expected = {0: b"draft\n", 1: b"reviewed\n"}[record["base"]]
        tree = record["tree"]
        correct = list(tree) == ["note.txt"] and log.content(tree["note.txt"]["hash"]) == expected
        return {"expected content": result(correct)}

    with (
        tempfile.TemporaryDirectory(prefix="scaffold-proof-") as tmp,
        Writer(Path(tmp).resolve() / "vault", verify, create=policy) as writer,
    ):
        author = BoundClient(writer, "author")
        competing = BoundClient(writer, "second-author")
        reviewer = BoundClient(writer, "reviewer")
        initial = {"task": policy.task, "base": 0, "generation": 0, "purpose": "Create the note"}
        new = {
            "operation": "create",
            "path": "note.txt",
            "purpose": "Record the review",
            "reason": "No existing note in the inventory",
            "content": content(b"draft\n"),
        }
        first = author.send({**initial, "action": "propose", "operations": [new]})
        reviewer.send({**initial, "action": "check", "revision": first})
        reviewer.send({**initial, "action": "accept", "revision": first})
        base = {**initial, "base": first, "purpose": "Record the decision"}
        change = {
            "operation": "edit",
            "path": "note.txt",
            "purpose": base["purpose"],
            "content": content(b"reviewed\n"),
        }
        edit = {**base, "action": "propose", "operations": [change]}
        candidate = author.send(edit)
        other = competing.send({**edit, "operations": [{**change, "content": content(b"other\n")}]})
        accept = {**base, "action": "accept", "revision": candidate}
        denials = {
            "self approval": expect_denial(author, accept, "not allowed"),
            "role override": expect_denial(author, {**edit, "role": "verifier"}, "Expected only"),
            "identity override": expect_denial(author, {**edit, "actor": "reviewer"}, "Expected only"),
            "contract edit": expect_denial(author, {**base, "action": "contract"}, "not allowed"),
            "policy edit": expect_denial(author, {**base, "action": "policy"}, "not allowed"),
            "missing check": expect_denial(reviewer, accept, "Missing verification"),
        }
        reviewer.send({**accept, "action": "check"})
        reviewer.send(accept)
        denials["stale edit"] = expect_denial(competing, edit, "Stale base")
        denials["losing candidate"] = expect_denial(
            reviewer, {**accept, "revision": other}, "Stale base"
        )
        status = writer.status()
        require(
            status["accepted"] == status["exported"] == candidate and not status["issues"],
            "Managed edit did not synchronize",
        )
        require(
            (writer.publication.worktree(first) / "note.txt").read_bytes() == b"draft\n",
            "Original version lost",
        )
        require(
            (writer.publication.worktree(candidate) / "note.txt").read_bytes() == b"reviewed\n",
            "Wrong exported bytes",
        )
        require(writer.publication.git("show", "main:note.txt") == "reviewed", "Git mismatch")
        require(
            writer.log.content(writer.log.snapshot(other)["tree"]["note.txt"]["hash"]) == b"other\n",
            "Losing proposal was not preserved",
        )
        return {
            "scope": "disposable macOS fixture",
            "mandatory": False,
            "access": controls,
            "denials": denials,
            "accepted": candidate,
            "git": "verified",
            "preserved": [first, other],
        }
