"""Trusted service unit and integration checks. These do not prove OS isolation."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agentic_scaffold.model import Rejected, Task, digest
from agentic_scaffold.proof import content, result
from agentic_scaffold.service import Writer


TASK = Task(
    "FILES",
    "Record one text and one binary asset",
    "designer",
    ("author", "second"),
    "reviewer",
    ("folder", "a", "b", "folder/b", "A", "folder/c"),
    ("readback",),
)


def check_bytes(log, record):
    for item in record["tree"].values():
        if item["kind"] == "file" and item["hash"] != digest(log.content(item["hash"])):
            return {"readback": result(False)}
    return {"readback": result(True)}


def change(operation, path, data=None, **kw):
    op = {"operation": operation, "path": path, "purpose": f"Exercise {operation}", **kw}
    if data is not None:
        op["content"] = content(data)
    if operation in {"create", "mkdir"}:
        op.setdefault("examined", [])
        op.setdefault("reason", "First asset for this purpose")
    return op


def base_request(writer):
    return {
        "task": writer.task.task,
        "base": writer.log.get("accepted"),
        "generation": writer.log.get("generation"),
        "purpose": "Test the assignment",
    }


def submit(writer, *ops, actor="author"):
    return writer.request(actor, {**base_request(writer), "action": "propose", "operations": list(ops)})


def review(writer, number, action="check"):
    return writer.request("reviewer", {**base_request(writer), "action": action, "revision": number})


def complete(writer, *ops):
    number = submit(writer, *ops)
    review(writer, number)
    review(writer, number, "accept")
    return number


class WriterCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="writer test ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.vault = self.root / "private"
        self.writer = Writer(self.vault, check_bytes, create=TASK)
        self.addCleanup(self.writer.log.close)

    def test_complete_lifecycle(self):
        for index, data in enumerate([b"greetings\n", bytes(range(256))]):
            with self.subTest(binary=bool(index)):
                writer = self.writer
                if index == 0:
                    complete(writer, change("mkdir", "folder"))
                original = complete(writer, change("create", "a", data, examined=["folder"]))
                file_id = writer.status()["inventory"]["a"]["id"]
                edited = complete(writer, change("edit", "a", data + b"2"))
                complete(writer, change("rename", "a", destination="b"))
                complete(writer, change("move", "b", destination="folder/b"))
                complete(writer, change("archive", "folder/b"))
                self.assertEqual(writer.status()["file_history"][file_id][-1]["status"], "archived")
                complete(writer, change("restore", "a", from_revision=edited, from_path="a"))
                self.assertEqual(writer.status()["inventory"]["a"]["hash"], digest(data + b"2"))
                complete(writer, change("delete", "a"))
                self.assertEqual(writer.status()["file_history"][file_id][-1]["status"], "deleted")
                latest = complete(writer, change("restore", "a", from_revision=original, from_path="a"))
                status = writer.status()
                self.assertEqual(status["issues"], [])
                self.assertEqual(status["inventory"]["a"]["id"], file_id)
                self.assertEqual(status["inventory"]["a"]["version"], latest)
                self.assertEqual((writer.publication.worktree(latest) / "a").read_bytes(), data)
                self.assertEqual(
                    [e["operation"] for e in status["file_history"][file_id]],
                    ["create", "edit", "rename", "move", "archive", "restore", "delete", "restore"],
                )
                complete(writer, change("delete", "a"))

    def test_invalid_requests_do_not_mutate(self):
        writer = self.writer
        complete(writer, change("create", "a", b"saved"))
        saved = writer.status()
        for op in [
            change("create", "a", b"overwrite", examined=["a"]),
            change("create", "A", b"case collision", examined=["a"]),
            change("create", "b", b"unexamined"),
            change("create", "b", b"", examined=["a"], reason=" "),
            change("mkdir", "folder", examined=["a"], purpose=""),
            change("move", "a", destination="../a"),
            change("edit", "a", b"saved"),
            change("edit", "a", content="bad data"),
            change("edit", "a", b"changed", role="designer"),
            change("edit", "not-assigned", b"no"),
            change("create", "folder/c", b"orphan", examined=["a"]),
            change("restore", "b", from_revision=1, from_path="a"),
            *[
                change("create", p, b"invalid")
                for p in (
                    "/tmp/evil",
                    "..",
                    "a//b",
                    "a/./b",
                    "C:\\file",
                    ".Git/config",
                    ".git",
                    "a/../b",
                    "./a",
                    "a\x00",
                    "a/",
                )
            ],
        ]:
            with self.subTest(op=op["operation"], name=op["path"]), self.assertRaises(Rejected):
                submit(writer, op)
        self.assertEqual(writer.status()["inventory"], saved["inventory"])
        self.assertEqual(writer.status()["proposals"], [])
        self.assertEqual(writer.log.db.execute("SELECT COUNT(*) FROM objects").fetchone()[0], 1)

    def test_tampering_is_not_silently_repaired(self):
        writer = self.writer
        complete(writer, change("create", "a", b"known"))
        view = writer.publication.worktree(1)
        (view / "a").write_bytes(b"unknown")
        (view / "extra").mkdir()
        issues = writer.status()["issues"]
        self.assertIn("Changed file: a", issues)
        self.assertIn("Unexpected path: extra", issues)
        with self.assertRaises(Rejected):
            writer.publish()
        self.assertEqual((view / "a").read_bytes(), b"unknown")
        with self.assertRaises(Rejected):
            submit(writer, change("edit", "a", b"proposed"))
        (view / "a").unlink()
        self.assertIn("Missing path: a", writer.status()["issues"])
        target = self.root / "external"
        target.write_bytes(b"known")
        (view / "a").symlink_to(target)
        self.assertIn("Unsafe or changed file type: a", writer.status()["issues"])
        (view / "a").unlink()
        os.link(target, view / "a")
        self.assertIn("Unsafe or changed file type: a", writer.status()["issues"])
        self.assertEqual(target.read_bytes(), b"known")

    def test_two_actual_writers_racing(self):
        writer = self.writer
        requests = []
        for actor in TASK.implementers:
            number = submit(writer, change("create", "a", actor.encode()), actor=actor)
            review(writer, number)
            requests.append({**base_request(writer), "action": "accept", "revision": number})

        def compete(request):
            with Writer(self.vault, check_bytes) as other:
                try:
                    return other.request("reviewer", request)
                except Rejected as exc:
                    self.assertIn("Stale base", str(exc))
                    return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compete, requests))
        self.assertEqual(results.count(None), 1)
        winner = writer.status()["accepted"]
        self.assertEqual(writer.status()["issues"], [])
        self.assertEqual(
            (writer.publication.worktree(winner) / "a").read_bytes(),
            TASK.implementers[winner - 1].encode(),
        )
        self.assertTrue(writer.status()["proposals"][0]["stale"])

    def test_history_and_backup(self):
        writer = self.writer
        complete(writer, change("create", "a", b"known"))
        complete(writer, change("edit", "a", bytes(range(256))))
        with self.assertRaises(sqlite3.IntegrityError):
            writer.log.db.execute("UPDATE objects SET content=x'12'")
        backup = self.root / "backup"
        writer.log.backup(backup)
        restored = Writer.restore_copy(backup, self.root / "recovered", check_bytes)
        self.assertEqual(restored, writer.status())
        with self.assertRaises(FileExistsError):
            Writer.restore_copy(backup, self.vault, check_bytes)

    def test_skipped_or_failing_required_check(self):
        for status in ("skipped", "unavailable", "failed", "unknown"):
            number = submit(self.writer, change("create", "a", b"candidate"))
            self.writer.verify = lambda log, record, status=status: {"readback": {"status": status}}
            review(self.writer, number)
            self.writer.verify = check_bytes
            review(self.writer, number)
            with self.assertRaisesRegex(Rejected, "inconsistent"):
                review(self.writer, number, "accept")
        self.assertEqual(self.writer.status()["accepted"], 0)

    def test_interrupted_exports_preserve_unexpected_work(self):
        def stop(stage):
            if stage == "checkout":
                raise InterruptedError("Simulated interruption after checkout")

        self.writer.checkpoint = stop
        with self.assertRaises(InterruptedError):
            complete(self.writer, change("create", "a", b"pending"))
        work = self.writer.publication.worktree(1)
        (work / "a").write_bytes(b"personal draft")
        with Writer(self.vault, check_bytes) as fresh:
            with self.assertRaisesRegex(Rejected, "Unexplained"):
                fresh.publish()
            self.assertEqual(fresh.status()["exported"], 0)
            self.assertEqual((work / "a").read_bytes(), b"personal draft")
            self.assertEqual(fresh.log.content(fresh.status()["inventory"]["a"]["hash"]), b"pending")

    def test_git_competitor(self):
        writer = self.writer
        candidate = submit(writer, change("create", "a", b"proposed"))
        review(writer, candidate)

        def interrupt(stage):
            if stage == "accepted":
                raise InterruptedError

        writer.checkpoint = interrupt
        with self.assertRaises(InterruptedError):
            review(writer, candidate, "accept")
        git = writer.publication.git
        old = writer.publication.head()
        other = git("commit-tree", "main^{tree}", "-p", old, "-m", "External commit")
        git("update-ref", "refs/heads/main", other, old)
        with self.assertRaisesRegex(Rejected, "update-ref"):
            writer.publish()
        self.assertEqual(writer.publication.head(), other)
        self.assertNotEqual(writer.status()["accepted"], writer.status()["exported"])


class InterruptionTests(unittest.TestCase):
    def test_kill_and_restart(self):
        stages = (
            "objects",
            "recorded",
            "proposed",
            "decision",
            "accepted",
            "staged",
            "checkout",
            "git",
            "export_record",
            "synchronized",
        )
        for stage in stages:
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as tmp:
                vault = Path(tmp).resolve() / "store"
                proc = subprocess.run(
                    [sys.executable, "-I", "-B", __file__, "interrupt", str(vault), stage],
                    capture_output=True,
                    text=True,
                    timeout=25,
                )
                self.assertEqual(proc.returncode, 86, proc.stderr)
                with Writer(vault, check_bytes) as fresh:
                    expected = 1 if stage in stages[:4] else 2
                    self.assertEqual(fresh.log.get("accepted"), expected)
                    if stage in stages[4:-1]:
                        self.assertIn("Accepted revision awaits export", fresh.status()["issues"])
                    fresh.publish()
                    fresh.publish()
                    self.assertEqual(fresh.status()["issues"], [])
                    self.assertEqual((fresh.publication.worktree(1) / "a").read_bytes(), b"first")
                    value = b"first" if expected == 1 else b"second"
                    self.assertEqual((fresh.publication.worktree(expected) / "a").read_bytes(), value)
                    self.assertEqual(fresh.publication.git("show", "main:a"), value.decode())
                    if stage in {"proposed", "decision"}:
                        self.assertEqual(fresh.status()["proposals"][0]["revision"], 2)
                    if stage == "staged":
                        saved = fresh.status()["preserved_staging"]
                        self.assertEqual(len(saved), 1)
                        self.assertEqual(
                            (vault / "interrupted" / saved[0] / "new/a").read_bytes(), b"second"
                        )
                        self.assertFalse(list((vault / "exports").glob("pending-*")))


def interrupted(vault, target):
    def stop(stage):
        if stage == target:
            os._exit(86)

    with Writer(vault, check_bytes, create=TASK) as writer:
        complete(writer, change("create", "a", b"first"))
        writer.checkpoint = stop
        complete(writer, change("edit", "a", b"second"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["interrupt"]:
        interrupted(Path(sys.argv[2]), sys.argv[3])
    else:
        unittest.main(verbosity=2)
