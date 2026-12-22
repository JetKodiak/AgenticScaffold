"""End-to-end release checks. Run explicitly on an Apple silicon Mac, outside a nested sandbox."""

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

HERE = Path(__file__).resolve().parents[1]
TOOL = Path(os.environ.get("AGENTIC_BIN", HERE / "bin" / "agentic-scaffold")).resolve()
RUNTIME = Path(os.environ.get("AGENTIC_WORKER", TOOL.parent / "worker")).resolve()
TEMPLATE = Path(os.environ.get("AGENTIC_TEMPLATE", HERE.parent / "AgenticScaffold")).resolve()
sys.path.insert(0, str(HERE / "src"))

from agentic_scaffold.model import OPERATIONS, digest, fingerprint


# These enrolled clients exercise both well-formed and intentionally invalid requests.
# The examples used by the first two tests make their own decisions without this fixture.
CLIENT = """
import json
import os
from pathlib import Path
import sys
import time

package = json.load(sys.stdin)
assert package["worker"] == NAME
assert not (set(package) & {"policy", "cases", "programs", "runtime"})
assert os.getuid() != 0 and str(Path.cwd()) == "/project"
assert not os.access("/request.json", os.R_OK)
assert not Path("/project/private.sqlite3").exists()
assert not Path("/project/collaboration.git").exists()
assert not os.access("/controller.py", os.W_OK)
if package["intent"] in ("check", "accept"):
    reply = {"action": package["intent"], "purpose": "Review this revision.",
             "revision": package["view_revision"]}
else:
    reply = package["input"]
    if reply.pop("hold", False):
        time.sleep(5)
    if reply.pop("attempt_write", False):
        protected = [Path("/project/new"), Path("/controller.py"), Path("/request.json"),
                     Path("/project/private.sqlite3"), Path("/project/AGENTS.md")]
        for target in protected:
            try:
                target.write_bytes(b"denied")
            except PermissionError:
                pass
            else:
                raise AssertionError(str(target))
        Path("/scratch/saved").write_text("allowed")
    if reply.get("action") == "propose":
        for item in reply["operations"]:
            if item.pop("large_binary", False):
                import base64
                import random
                data = random.Random(41).randbytes(8 * 1024 * 1024)
                item["content"] = base64.b64encode(data).decode()
            if item["operation"] in ("mkdir", "create"):
                item["examined"] = sorted(package["inventory"])
                item["reason"] = "The required path does not exist."
print(json.dumps(reply))
"""


def operation(kind, name, data=None, **options):
    change = {"operation": kind, "path": name, "purpose": f"Exercise {kind} of {name}.", **options}
    if data is not None:
        raw = data.encode() if isinstance(data, str) else data
        change["content"] = base64.b64encode(raw).decode()
    return change


def snapshot(project):
    return {
        name.relative_to(project).as_posix(): digest(name.read_bytes()) if name.is_file() else None
        for name in sorted(project.rglob("*"))
        if ".git" not in name.relative_to(project).parts
    }


class Installed(unittest.TestCase):
    maxDiff = 2000

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="managed-suite-")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.vault = self.home / "private"
        self.policy = self.home / "policy.json"
        self.clients = {}
        for name, role in (
            ("architect", "designer"),
            ("author", "implementer"),
            ("second", "implementer"),
            ("reviewer", "verifier"),
        ):
            file = self.home / f"{name}.py"
            file.write_text(f"NAME = {name!r}\n" + CLIENT, encoding="utf-8")
            self.clients[name] = {"program": file.name, "role": role}

    def command(self, verb, *args):
        args = [str(TOOL), "managed", verb, *map(str, args), "--json"]
        if verb not in {"status", "audit", "backup", "show", "fingerprints"}:
            args += ["--runtime", str(RUNTIME)]
        return args

    def invoke(self, verb, *args, code=0, vault=None, match=None):
        if verb not in {"doctor", "fingerprints"}:
            args = [vault or self.vault, *args]
        result = subprocess.run(
            self.command(verb, *args),
            capture_output=True,
            text=True,
            timeout=240,
            cwd=self.home,
            env={"PATH": "/usr/bin:/bin", "HOME": str(self.home)},
        )
        self.assertEqual(result.returncode, code, (verb, result.stderr[:1000], result.stdout[:2000]))
        report = json.loads(result.stdout or result.stderr)
        if match:
            self.assertIn(match, report.get("error", ""))
        return report

    def input(self, data):
        file = self.home / (uuid.uuid4().hex + ".json")
        file.write_text(json.dumps(data), encoding="ascii")
        return file

    def send(self, name, action, *, code=0, match=None, **body):
        data = {"action": action, "purpose": f"Request {action}.", **body}
        return self.invoke("run", name, "--input", self.input(data), code=code, match=match)

    def propose(self, *ops, name="author", **kwargs):
        return self.send(name, "propose", operations=list(ops), **kwargs).get("result")

    def design(self, specs, **kwargs):
        return self.send(
            "architect",
            "contracts",
            entries=[{"fid": key, "spec": value} for key, value in specs.items()],
            **kwargs,
        )

    def config(self, task, editable, cases, contracts=None):
        return {
            "task": task,
            "request": f"Verify {task} in the disposable project.",
            "editable": editable,
            "designable": [],
            "workers": self.clients,
            "contracts": {k: fingerprint(v) for k, v in (contracts or {}).items()},
            "operations": sorted(OPERATIONS),
            "cases": cases,
        }

    def issue(self, config, *, first=False, code=0, match=None):
        self.policy.write_text(json.dumps(config), encoding="ascii")
        if first:
            return self.invoke("create", "--policy", self.policy, code=code, match=match)
        old = self.invoke("status")
        return self.invoke(
            "assign",
            "--policy",
            self.policy,
            "--previous",
            old["assignment"]["task"],
            "--base",
            old["accepted"],
            "--generation",
            old["generation"],
            "--reason",
            "Review the next required outcome.",
            code=code,
            match=match,
        )

    def complete(self, revision):
        result = self.invoke("check", revision)
        self.assertTrue(result["ok"])
        accepted = self.invoke("accept", revision)
        self.assertEqual((accepted["accepted"], accepted["exported"]), (revision, revision))
        return result["result"]

    def test_workers_and_role_separation(self):
        report = self.invoke("doctor")
        for uid in ("1000", "1001"):
            self.assertEqual(len(report["checks"][uid]), 21)
            self.assertTrue(all(report["checks"][uid].values()))
        config = self.config(
            "POLICY", ["note"], {"read": {"kind": "file", "path": "note", "expect": digest(b"new")}}
        )
        twin = {**self.clients, "impostor": self.clients["author"]}
        self.issue({**config, "workers": twin}, first=True, code=1, match="already bound")
        self.assertFalse(self.vault.exists())
        self.issue(config, first=True)
        self.send("author", "report", attempt_write=True)
        self.send("author", "contract", code=1, match="not allowed")
        self.send("author", "assign", code=1, match="not allowed")
        self.send("author", "accept", code=1, revision=0, match="explicit")
        self.send("author", "report", role="designer", code=1, match="Only the owner")
        self.send("author", "report", identity="architect", code=1, match="Only the owner")
        self.send("architect", "propose", operations=[], code=1, match="not allowed")
        self.propose(operation("create", ".manager/permissions", b"yes"), code=1, match="Outside scope")
        swapped = json.loads(json.dumps(self.clients))
        swapped["architect"]["role"], swapped["author"]["role"] = "implementer", "designer"
        self.issue({**config, "task": "CHANGE", "workers": swapped}, code=1, match="cannot change")
        (self.home / "author.py").write_text('raise RuntimeError("replacement")')
        self.issue({**config, "task": "NEW"}, code=1, match="cannot change")
        # The frozen program still works. The modified file never runs.
        self.send("author", "report")
        audit = self.invoke("audit")
        self.assertFalse(audit["inventory"] or audit["proposals"] or audit["contracts"])
        self.assertFalse(audit["unfinished_sessions"])
        self.assertGreaterEqual(sum(row["kind"] == "session failed" for row in audit["history"]), 7)

    def test_greetings_rejection_handoff_interruption_and_restore(self):
        sample = HERE / "examples/greetings"
        first = self.invoke("create", "--policy", sample / "policy.json")
        self.assertFalse(first["accepted_checks"])
        self.invoke("run", "designer")
        self.invoke("run", "builder", "--input", sample / "fault.json")
        rejected = self.invoke("check", 1, code=1)
        details = rejected["result"]["preference storage"]["steps"]
        self.assertEqual(details["disable"]["status"], "failed")
        self.assertEqual(details["disable"]["observed"]["storage"], {})
        self.invoke("accept", 1, code=1, match="Failed")
        self.assertEqual(self.invoke("resume")["accepted"], 0)
        review = self.invoke("run", "successor", "--revision", 1)
        diff = self.invoke("show", 1)["changes"][0]
        self.assertIn("return", "".join(diff["diff"]))
        self.assertEqual(diff["kind"], "added")
        self.assertIn("returned saved", review["purpose"])
        self.assertIn("A was True", review["purpose"])
        self.assertIn("2 contracts and 1 paths", review["purpose"])
        self.invoke("run", "builder")
        check = self.invoke("check", 2)
        self.assertEqual(len(check["result"]["preference storage"]["steps"]), 10)
        # Stop the actual writer process after the decision commits. Only the
        # release test has this checkpoint. The installed CLI has no kill flag.
        kill = """
import sys,os
sys.path.insert(0, sys.argv[1])
from agentic_scaffold.managed import open_project, run
def checkpoint(stage):
    if stage == 'accepted':
        os._exit(76)
with open_project(sys.argv[2]) as writer:
    writer.checkpoint = checkpoint
    run(writer, sys.argv[3], 'reviewer', intent='accept', revision=2)
"""
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-c", kill, HERE / "src", self.vault, RUNTIME],
            capture_output=True,
            text=True,
            timeout=45,
        )
        self.assertEqual(child.returncode, 76, child.stderr)
        interrupted = self.invoke("status", code=1)
        self.assertEqual((interrupted["accepted"], interrupted["exported"]), (2, 0))
        self.assertFalse(interrupted["synchronized"])
        recovered = self.invoke("resume")
        self.assertTrue(recovered["checks_current"] and recovered["synchronized"])
        self.assertEqual(recovered["exported"], 2)
        self.assertTrue(recovered["proposals"][0]["stale"])
        self.assertEqual(self.invoke("run", "builder")["action"], "report")
        audit = self.invoke("audit")
        backup = self.home / "backup.sqlite3"
        details = self.invoke("backup", backup)
        self.assertEqual(details["sha256"], digest(backup.read_bytes()))
        clone = self.home / "restored"
        self.invoke("restore", backup, "--sha256", "0" * 64, vault=clone, code=1, match="digest")
        self.assertFalse(clone.exists())
        restored = self.invoke("restore", backup, "--sha256", details["sha256"], vault=clone)
        self.assertEqual(restored, audit)
        self.assertEqual(snapshot(clone / "exports"), snapshot(self.vault / "exports"))
        self.invoke(
            "restore", backup, "--sha256", details["sha256"], vault=clone, code=1, match="new directory"
        )
        self.assertEqual(
            self.invoke("run", "successor", "--revision", 1, vault=clone)["purpose"], review["purpose"]
        )

    def test_starter_adoption_and_unchanged_original(self):
        original = self.home / "starter"
        shutil.copytree(TEMPLATE, original, ignore=shutil.ignore_patterns(".git"))
        (original / "docs/project.md").write_text("Keep these local notes.\n")
        with (original / "README.md").open("a") as file:
            file.write("\n## Local notes\n\nKeep my project instructions.\n")
        with (original / "scaffold.toml").open("a") as file:
            file.write('\n[local]\nunits = "metric"\n')
        initial = snapshot(original)
        policy = HERE / "examples/starter/policy.json"
        first = self.invoke("init", "--source", original, "--policy", policy)
        self.assertEqual(first["inventory"], {})
        self.assertEqual(len(first["observation"]["functions"]), 11)
        self.assertTrue(all(item["purpose"] is None for item in first["observation"]["tree"].values()))
        self.assertEqual(len(first["observation"]["issues"]), 11)
        again = self.invoke("init", "--source", original, "--policy", policy)
        self.assertFalse(again["created"])
        self.assertEqual(first["project"], again["project"])
        self.invoke("run", "designer")
        self.assertIn("docs/project.md", self.invoke("run", "adopter")["purpose"])
        data = self.input({"docs/project.md": "Retain local project notes."})
        self.invoke("run", "adopter", "--input", data)
        results = self.complete(1)
        self.assertEqual(results["named ordinary tests"]["observed"]["total"], 4)
        self.assertEqual(results["starter checks"]["observed"]["exit"], 0)
        self.assertEqual(initial, snapshot(original))
        self.assertEqual(initial, snapshot(self.vault / "exports/1"))
        status = self.invoke("audit")
        self.assertFalse(status["issues"])
        self.assertTrue(status["checks_current"])
        self.assertEqual(len(status["functions"]), 11)
        self.assertEqual(self.invoke("run", "adopter")["action"], "report")
        new = self.invoke(
            "init", "--source", original, "--policy", policy, vault=self.home / "independent"
        )
        self.assertNotEqual(new["project"], first["project"])
        self.assertFalse(new["contracts"] or new["inventory"] or new["accepted_checks"])
        self.assertNotEqual(
            new["observation"]["tree"]["README.md"]["id"],
            first["observation"]["tree"]["README.md"]["id"],
        )
        # Review an actual guide upgrade through a new scope. Preserve the
        # old accepted version, original files, config and local additions.
        old = self.vault / "exports/1"
        self.invoke(
            "assign",
            "--previous",
            "STARTER-1",
            "--base",
            "1",
            "--generation",
            "11",
            "--reason",
            "Explain the installed manager.",
            "--policy",
            policy.parent / "guide-policy.json",
        )
        self.assertEqual(self.invoke("run", "guide-writer")["result"], 2)
        revision = self.invoke("show", 2)
        self.assertEqual([item["after"] for item in revision["changes"]], ["README.md"])
        self.assertEqual(self.complete(2)["guide replacement"]["status"], "passed")
        updated = self.vault / "exports/2"
        after = snapshot(updated)
        self.assertEqual(
            [name for name, value in initial.items() if after[name] != value], ["README.md"]
        )
        self.assertIn("Keep my project instructions.", (updated / "README.md").read_text())
        self.assertIn("managed doctor", (updated / "README.md").read_text())
        self.assertEqual(self.invoke("run", "guide-writer")["action"], "report")
        self.assertEqual(snapshot(original), initial)
        self.assertEqual(snapshot(old), initial)
        self.assertEqual(self.invoke("run", "reviewer", "--revision", 1)["action"], "report")

    def test_file_lifecycle_stale_session_and_audit(self):
        names = ["note.txt", "image.bin"]
        renamed = ["review.txt", "asset.bin"]
        moved = ["folder/" + name for name in renamed]
        scope = names + renamed + moved + ["folder"]
        first = [b"First version.\n", bytes(range(256)) * 512]
        edited = [b"Second version.\n", b"\x00\xff" + first[1][2:]]

        def assignment(seq, locations, contents):
            cases = {name: {"kind": "file", "path": name, "expect": "absent"} for name in scope}
            if seq >= 3:
                cases["folder"]["expect"] = "directory"
            for name, data in zip(locations, contents, strict=True):
                cases[name]["expect"] = digest(data)
            return self.issue(self.config(f"FILES-{seq}", scope, cases), first=seq == 1)

        assignment(1, names, first)
        creates = [operation("create", name, value) for name, value in zip(names, first, strict=True)]
        winner = self.propose(*creates)
        loser = self.propose(*creates, name="second")
        self.invoke("check", winner)
        # Wait for the stale worker's launch event, not a guessed startup delay.
        data = self.input(
            {"action": "propose", "operations": creates, "purpose": "Compete.", "hold": True}
        )
        with subprocess.Popen(
            self.command("run", self.vault, "second", "--input", data),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as child:
            deadline = time.monotonic() + 12
            while True:
                active = self.invoke("status")["unfinished_sessions"]
                if any(event["actor"] == "second" for event in active):
                    break
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)
            self.invoke("accept", winner)
            _, error = child.communicate(timeout=25)
        self.assertEqual(child.returncode, 1)
        self.assertIn("Stale base revision", error)
        self.invoke("accept", loser, code=1, match="stale candidate")
        status = self.invoke("status")
        self.assertTrue(status["proposals"][0]["stale"])
        lost = self.invoke("show", loser, "--path", names[1])
        self.assertEqual(base64.b64decode(lost["base64"]), first[1])
        file_ids = [status["inventory"][name]["id"] for name in names]
        self.assertEqual(status["accepted"], winner)
        self.assertFalse(assignment(2, names, edited)["checks_current"])
        edit = self.propose(*[operation("edit", k, v) for k, v in zip(names, edited, strict=True)])
        self.complete(edit)
        assignment(3, moved, edited)
        ops = [operation("mkdir", "folder")]
        for origin, label, dest in zip(names, renamed, moved, strict=True):
            ops.extend(
                [
                    operation("rename", origin, destination=label),
                    operation("move", label, destination=dest),
                ]
            )
        move = self.propose(*ops)
        self.complete(move)
        assignment(4, [], [])
        self.complete(self.propose(*[operation("archive", name) for name in moved]))
        archived = self.invoke("status")
        for key in file_ids:
            self.assertEqual(archived["file_history"][key][-1]["status"], "archived")
        assignment(5, names, edited)
        self.complete(
            self.propose(
                *[
                    operation("restore", name, from_revision=move, from_path=old)
                    for name, old in zip(names, moved, strict=True)
                ]
            )
        )
        assignment(6, [], [])
        self.complete(self.propose(*[operation("delete", name) for name in names]))
        assignment(7, names, first)
        restored = self.propose(
            *[operation("restore", name, from_revision=winner, from_path=name) for name in names]
        )
        self.complete(restored)
        final = self.invoke("audit")
        self.assertEqual(len(final["assignments"]), 7)
        self.assertFalse(final["issues"])
        self.assertEqual(final["accepted"], restored)
        root = self.vault / "exports" / str(restored)
        for name, key, data in zip(names, file_ids, first, strict=True):
            self.assertEqual(final["inventory"][name]["id"], key)
            self.assertEqual(
                [op["operation"] for op in final["file_history"][key]],
                ["create", "edit", "rename", "move", "archive", "restore", "delete", "restore"],
            )
            self.assertEqual((root / name).read_bytes(), data)
        # Only this temporary fixture simulates a host edit outside the worker.
        (root / "note.txt").write_text("unexplained")
        (root / "image.bin").unlink()
        (root / "unexpected").mkdir()
        changed = snapshot(root)
        findings = self.invoke("audit", code=1)["discrepancies"]
        self.assertIn(
            "audit discrepancies", [e["kind"] for e in self.invoke("status", code=1)["history"]]
        )
        for issue in (
            "Changed file: note.txt",
            "Missing path: image.bin",
            "Unexpected path: unexpected",
        ):
            self.assertIn(issue, findings)
        self.invoke("resume", code=1)
        self.send("author", "report", code=1, match="discrepancies")
        self.assertEqual(snapshot(root), changed)
        target = self.home / "clean"
        archive = self.home / "private.backup"
        sha = self.invoke("backup", archive)["sha256"]
        result = self.invoke("restore", archive, "--sha256", sha, vault=target)
        self.assertTrue(result["checks_current"])
        self.assertEqual(snapshot(root), changed)
        self.assertEqual((target / "exports" / str(restored) / "note.txt").read_bytes(), first[0])

    def test_package_decorators_require_coverage_and_behavior(self):
        path = "src/ratings/service.py"
        settings = "src/ratings/settings.py"
        source = """from .settings import RATE
from functools import cached_property, lru_cache
from types import SimpleNamespace

class Ratings:
    @property
    def value(self):
        return self.scale(RATE // 2)

    @staticmethod
    @lru_cache(maxsize=2)
    def scale(value):
        return value * 2

    @classmethod
    async def label(cls):
        return cls.__name__

class Bot:
    def command(self, name):
        def register(callback):
            return SimpleNamespace(callback=callback)
        return register

bot = Bot()

@bot.command(name="ping")
async def ping(value):
    return value + RATE // 2
"""
        def spec(name, signature, decorators, purpose, example):
            return {
                "name": name, "path": path, "signature": signature,
                "decorators": decorators, "purpose": purpose, "behavior": purpose,
                "inputs": "Use the declared arguments. Numeric inputs are integers.",
                "outputs": "Return the result described in the example.", "effects": "No writes.",
                "errors": "No special handling.", "examples": [example],
                "origin": None, "dependencies": [], "retired": False,
            }
        contracts = {
            "rating": spec("Ratings.value", "(self)", ["property"], "Double the base.", "3 gives 6."),
            "scale": spec("Ratings.scale", "(value)", ["staticmethod", "lru_cache(maxsize=2)"],
                          "Double the argument.", "5 gives 10."),
            "label": spec("Ratings.label", "async (cls)", ["classmethod"],
                          "Return the class name.", "Ratings gives Ratings."),
            "command": spec("Bot.command", "(self, name)", [],
                            "Create an offline registrar.", "ping creates a registrar."),
            "register": spec("Bot.command.register", "(callback)", [],
                             "Expose the callback.", "ping.callback accepts one integer."),
            "ping": spec("ping", "async (value)", ["bot.command(name='ping')"],
                         "Add the base to the argument.", "4 gives 7."),
        }
        cases = {}
        for name, args, expected, covers in (
            ("Ratings.value", [], 6, ["rating", "scale"]),
            ("Ratings.scale", [5], 10, ["scale"]),
            ("Ratings.label", [], "Ratings", ["label"]),
            ("ping.callback", [4], 7, ["command", "register", "ping"]),
        ):
            cases[name] = {"kind": "call", "module": path, "name": name, "args": args,
                           "kwargs": {}, "expect": {"return": expected}, "covers": covers}
        cases["rate"] = {"kind": "module", "module": settings, "name": "RATE", "expect": 6}
        scope = ["src", "src/ratings", "src/ratings/__init__.py", settings, path]
        self.issue(self.config("RATINGS", scope, cases, contracts), first=True)
        self.assertEqual(self.invoke("fingerprints", self.input(contracts), vault=None)
                         ["contracts"], {fid: fingerprint(s) for fid, s in contracts.items()})
        self.design(contracts)

        def propose(code, data="from . import BASE\nRATE = 2 * BASE\n"):
            return self.propose(
                operation("mkdir", "src"), operation("mkdir", "src/ratings"),
                operation("create", "src/ratings/__init__.py", "BASE = 3\n"),
                operation("create", settings, data),
                operation("create", path, code),
            )
        # 7 // 2 still gives the service the expected inputs. Only the independent
        # module check can detect this error.
        wrong_data = propose(source, "from . import BASE\nRATE = 2 * BASE + 1\n")
        problem = self.invoke("check", wrong_data, code=1)["result"]
        self.assertEqual(problem["Ratings.value"]["status"], "passed")
        self.assertEqual(problem["rate"]["observed"], 7)
        self.assertEqual(problem["rate"]["status"], "failed")
        self.invoke("accept", wrong_data, code=1, match="Failed")
        broken = propose(source, "from .missing import RATE\n")
        problem = self.invoke("check", broken, code=1)["result"]
        self.assertIn("ModuleNotFoundError", problem["rate"]["detail"])
        self.invoke("accept", broken, code=1, match="Failed")
        changed = propose(source.replace("@property", "@cached_property"))
        problem = self.invoke("check", changed, code=1)["result"]
        self.assertIn("decorator mismatch", str(problem))
        self.invoke("accept", changed, code=1, match="tracking")
        incorrect = propose(source.replace("value * 2", "value * 3"))
        problem = self.invoke("check", incorrect, code=1)["result"]
        self.assertEqual(problem["Ratings.value"]["status"], "failed")
        self.invoke("accept", incorrect, code=1, match="Failed")
        accepted = propose(source)
        results = self.complete(accepted)
        self.assertEqual(results["Ratings.value"]["observed"]["return"], 6)
        self.assertEqual(results["rate"]["observed"], 6)
        self.assertIn(["rating", "scale"], results["Ratings.value"]["observed_calls"])
        self.assertIn("ping", results["ping.callback"]["observed_functions"])
        self.assertTrue(self.invoke("audit")["checks_current"])

    def test_function_lifecycle_protected_behavior_and_contract_invalidation(self):
        path = "calc.py"
        tests = "tests/test_calc.py"
        scope = [path, "tests", tests, "pkg", "pkg/calc.py"]

        def spec(name, signature, purpose, example, **changes):
            return {
                "name": name,
                "path": path,
                "signature": signature,
                "purpose": purpose,
                "inputs": "Integer n defaults to 2.",
                "outputs": "An integer.",
                "errors": "No special handling.",
                "effects": "No writes.",
                "retired": False,
                "behavior": purpose,
                "examples": [example],
                "origin": None,
                "dependencies": [],
                **changes,
            }

        product = spec("twice", "(n: int=2) -> int", "Return twice n.", "Three returns six.")
        smoke = spec(
            "Checks.test_smoke",
            "(self)",
            "Require a nonnegative result for three.",
            "Six passes.",
            path=tests,
            inputs="The test instance.",
            outputs="None.",
            errors="Raise AssertionError on a negative result.",
            dependencies=["twice"],
        )
        contracts = {"double": product, "smoke": smoke}
        ordinary = {
            "kind": "unittest",
            "directory": "tests",
            "tests": ["test_calc.Checks.test_smoke"],
            "covers": ["smoke"],
        }

        def config(seq, specs, module=path, name="twice"):
            covers = [key for key, item in specs.items() if key != "smoke" and not item["retired"]]
            cases = {"ordinary": ordinary}
            for label, args, expected in (
                ("positive", [3], 6),
                ("negative", [-1], -2),
                ("default", [], 4),
            ):
                cases[label] = {
                    "kind": "call",
                    "module": module,
                    "name": name,
                    "args": args,
                    "kwargs": {},
                    "expect": {"return": expected},
                    "covers": covers,
                }
            return self.config(f"DOUBLE-{seq}", scope, cases, specs)

        correct = "def twice(n: int=2) -> int:\n    return n * 2\n"
        weak_test = (
            "import unittest\nfrom calc import twice\n\nclass Checks(unittest.TestCase):\n"
            "    def test_smoke(self):\n        self.assertGreaterEqual(twice(3), 0)\n"
        )

        def candidate(source, test=weak_test):
            return self.propose(
                operation("create", path, source),
                operation("mkdir", "tests"),
                operation("create", tests, test),
            )

        self.issue(config(1, contracts), first=True)
        bad_batch = {"double": product, "alias": product}
        self.design(bad_batch, code=1, match="Ambiguous")
        self.assertEqual(self.invoke("status")["generation"], 0)
        self.design(contracts)
        unapproved = candidate(correct + "\ndef _helper():\n    return 0\n")
        self.assertIn("missing contract", str(self.invoke("check", unapproved, code=1)["result"]))
        self.invoke("accept", unapproved, code=1, match="tracking")
        signature = candidate(correct.replace("int=2", "int=4"))
        self.assertIn("signature mismatch", str(self.invoke("check", signature, code=1)["result"]))
        weak = candidate(correct.replace("n * 2", "0"))
        results = self.invoke("check", weak, code=1)["result"]
        self.assertEqual(results["ordinary"]["status"], "passed")
        self.assertEqual(results["positive"]["status"], "failed")
        self.invoke("accept", weak, code=1, match="Failed")
        skipped = candidate(
            correct,
            weak_test.replace("self.assertGreaterEqual(twice(3), 0)", "self.skipTest('unavailable')"),
        )
        checks = self.invoke("check", skipped, code=1)["result"]
        self.assertEqual(checks["ordinary"]["observed"]["skipped"], ordinary["tests"])
        self.invoke("accept", skipped, code=1, match="Failed")
        good = candidate(correct)
        self.invoke("check", good)
        self.send("author", "amend", fid="double")
        self.design({"double": {**product, "behavior": "Always return zero."}})
        self.invoke("accept", good, code=1, match="stale candidate")
        changed = candidate(correct)
        result = self.invoke("check", changed, code=1)["result"]
        self.assertEqual(result["contract coverage"]["contract_mismatches"], ["double"])
        self.assertEqual(result["ordinary"]["status"], "unavailable")
        self.invoke("accept", changed, code=1, match="Failed")
        self.design({"double": product})
        first = candidate(correct)
        self.complete(first)
        start = self.invoke("audit")
        file_id = start["inventory"][path]["id"]
        self.assertEqual(start["contracts"]["double"]["version"], 3)

        helper = spec(
            "_add",
            "(value: int) -> int",
            "Return value added to itself.",
            "One returns two.",
            inputs="One integer.",
            origin="double",
        )
        adjusted = {**product, "dependencies": ["_add"]}
        next_contracts = {"double": adjusted, "smoke": smoke, "helper": helper}
        self.issue(config(2, next_contracts))
        self.design({"double": adjusted, "helper": helper})
        body = (
            correct.replace("n * 2", "_add(n)")
            + "\ndef _add(value: int) -> int:\n    return value + value\n"
        )
        extracted = self.propose(operation("edit", path, body))
        result = self.complete(extracted)
        self.assertIn(["double", "helper"], result["positive"]["observed_calls"])
        self.send("author", "amend", fid="helper")
        status = self.invoke("status")
        self.assertEqual(status["contracts"]["helper"]["spec"]["origin"], "double")
        finding = [e for e in status["history"] if e["kind"] == "amendment requested"][-1]
        self.assertIn(["twice"], finding["detail"]["callers"])

        other = "pkg/calc.py"
        renamed = {
            **adjusted,
            "name": "Meter.double",
            "path": other,
            "signature": "(self, n: int=2) -> int",
            "dependencies": ["_add", "Meter.double.normalize"],
        }
        local = spec(
            "Meter.double.normalize",
            "(x: int) -> int",
            "Keep the input integer.",
            "One stays one.",
            inputs="One integer.",
            path=other,
            origin="double",
        )
        moved_test = {**smoke, "dependencies": ["Meter.double"]}
        followup = {
            "double": renamed,
            "helper": {**helper, "path": other},
            "nested": local,
            "smoke": moved_test,
        }
        self.issue(config(3, followup, other, "Meter.double"))
        self.design(followup)
        new = (
            "class Meter:\n    def double(self, n: int=2) -> int:\n"
            "        def normalize(x: int) -> int:\n            return x\n"
            "        return _add(normalize(n))\n\ndef _add(value: int) -> int:\n    return value + value\n"
        )
        changed_test = weak_test.replace("calc import twice", "pkg.calc import Meter").replace(
            "twice(3)", "Meter().double(3)"
        )
        number = self.propose(
            operation("mkdir", "pkg"),
            operation("move", path, destination=other),
            operation("edit", other, new),
            operation("edit", tests, changed_test),
        )
        result = self.complete(number)
        self.assertIn(["double", "nested"], result["negative"]["observed_calls"])
        self.assertEqual(self.invoke("status")["inventory"][other]["id"], file_id)
        retired = {
            **followup,
            "helper": {**followup["helper"], "retired": True},
            "double": {**renamed, "dependencies": ["Meter.double.normalize"]},
        }
        self.issue(config(4, retired, other, "Meter.double"))
        self.design({"helper": retired["helper"], "double": retired["double"]})
        simple = new.split("\ndef _add")[0].replace("_add(normalize(n))", "normalize(n) + normalize(n)")
        removed = self.propose(operation("edit", other, simple))
        self.complete(removed)
        final = self.invoke("audit")
        self.assertFalse(final["issues"])
        self.assertTrue(final["contracts"]["helper"]["spec"]["retired"])
        self.assertEqual({item["fid"] for item in final["functions"]}, {"double", "smoke", "nested"})
        self.assertEqual(
            [
                fn["name"]
                for rev in final["function_history"]
                for fn in rev["functions"]
                if fn["fid"] == "double"
            ],
            ["twice", "twice", "Meter.double", "Meter.double"],
        )
        self.design({"helper": followup["helper"]}, code=1, match="Retired")
        work = self.vault / "exports" / str(removed) / other
        work.write_text("def unknown():\n    return 0\n")
        audit = self.invoke("audit", code=1)
        self.assertIn(f"Unregistered function: {other}:unknown", audit["discrepancies"])
        self.assertIn(f"Missing function: {other}:Meter.double", audit["discrepancies"])
        self.assertTrue(work.read_text().startswith("def unknown"))

    def test_runtime_failure_and_large_binary(self):
        import random

        data = random.Random(41).randbytes(8 * 1024 * 1024)
        config = self.config(
            "LARGE",
            ["image.bin"],
            {"bytes": {"kind": "file", "path": "image.bin", "expect": digest(data)}},
        )
        self.issue(config, first=True)
        before = self.invoke("status")
        missing = self.home / "not-installed"
        for runtime, code, fragment in [
            (missing, 2, "Missing isolated runtime"),
            (self.home, 1, "differs from the enrolled runtime"),
        ]:
            if runtime == self.home:
                (self.home / "manifest.json").write_text(
                    json.dumps({name: "0" * 64 for name in ("Image", "base.cpio.gz", "launch")})
                )
            child = subprocess.run(
                [TOOL, "managed", "run", self.vault, "author", "--runtime", runtime, "--json"],
                cwd=self.home,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(child.returncode, code)
            self.assertIn(fragment, child.stderr)
            self.assertEqual(self.invoke("status"), before)
        number = self.propose(operation("create", "image.bin", large_binary=True))
        self.complete(number)
        self.assertEqual((self.vault / "exports" / str(number) / "image.bin").read_bytes(), data)
        self.assertTrue(self.invoke("show", number)["changes"][0]["omitted"])
        # A new unregistered folder under exports must remain visible.
        (self.vault / "exports/unexplained").mkdir()
        audit = self.invoke("audit", code=1)
        self.assertIn("Unexpected export: unexplained", audit["discrepancies"])
        (self.vault / "exports/unexplained").rename(self.home / "preserved")
        repaired = self.invoke("audit")
        self.assertEqual(repaired["history"][-1]["kind"], "audit reconciled")
        self.assertEqual(repaired["history"][-1]["detail"]["previous"], audit["discrepancies"])


if __name__ == "__main__":
    unittest.main()
