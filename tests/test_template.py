"""Black-box template release checks. Point AGENTIC_TEMPLATE at a trusted checkout."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agentic_scaffold import __version__
from agentic_scaffold.inventory import scan
from agentic_scaffold.model import fingerprint as contract_digest
from agentic_scaffold.verification import validate_cases


TEMPLATE = Path(
    os.environ.get("AGENTIC_TEMPLATE", Path(__file__).resolve().parents[2] / "AgenticScaffold")
)


def fingerprint(root):
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


class TemplateRelease(unittest.TestCase):
    def setUp(self):
        if not (TEMPLATE / "scaffold.toml").is_file():
            self.fail("Set AGENTIC_TEMPLATE to the trusted template checkout")
        work = tempfile.TemporaryDirectory(prefix="starter release ")
        self.addCleanup(work.cleanup)
        self.home = Path(work.name)
        self.root = self.home / "project with spaces"
        shutil.copytree(
            TEMPLATE,
            self.root,
            ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".DS_Store", ".env", ".env.*"),
        )
        # A minimal PATH and a fresh noninteractive shell on each call.
        bindir = self.home / "bin"
        bindir.mkdir()
        (bindir / "python3").symlink_to(sys.executable)
        self.env = {"HOME": str(self.home), "PATH": f"{bindir}:/usr/bin:/bin", "LC_ALL": "C"}

    def shell(self, command, code=0, cwd=None):
        result = subprocess.run(
            ["/bin/sh", "-c", command],
            cwd=cwd or self.root,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=25,
        )
        self.assertEqual(result.returncode, code, result.stdout)
        return result.stdout

    def test_brand_new_shell_and_satisfied_assignment(self):
        before = fingerprint(self.root)
        self.assertFalse(any(p.endswith((".sqlite", ".sqlite3", ".db", ".pem")) for p in before))
        self.assertFalse((self.root / ".git").exists())
        for _ in range(2):
            msg = self.shell("python3 -I -B src/preflight.py pass pass")
            self.assertEqual(msg.strip(), "Already satisfied. Leave the program unchanged.")
            self.assertIn("Unverified.", self.shell("python3 -I -B src/preflight.py unknown pass", 1))
            self.assertIn("OK", self.shell("python3 -I -B scripts/check.py"))
            self.assertEqual(before, fingerprint(self.root))
        self.assertIn("OK", self.shell("python3 -I -B ../scripts/check.py", cwd=self.root / "src"))
        self.assertEqual(before, fingerprint(self.root))

    def test_failure_sensitivity(self):
        for path, data in [
            ("scaffold.toml", "format = 2"),
            ("docs/architecture.md", "[lost](nowhere.md)"),
            ("docs/requirements.md", "<<<<<<< us\n=======\n>>>>>>> them\n"),
            ("src/broken.py", "def syntax error("),
            (
                "tests/test_more.py",
                "import unittest\nclass T(unittest.TestCase):\n @unittest.skip('missing')\n def test_skip(self): pass",
            ),
            (
                "tests/test_more.py",
                "import unittest\nclass T(unittest.TestCase):\n def test_failure(self): self.fail('failure')",
            ),
        ]:
            with self.subTest(path=path, data=data):
                file = self.root / path
                original = file.read_bytes() if file.is_file() else None
                file.write_text(data, encoding="utf-8")
                self.shell("python3 -I -B scripts/check.py", 1)
                if original is None:
                    file.unlink()
                else:
                    file.write_bytes(original)
        (self.root / "tests/test_preflight.py").write_text("", encoding="utf-8")
        self.assertIn("Incomplete test run", self.shell("python3 -I -B scripts/check.py", 1))
        (self.root / "docs/tasks").rename(self.root / "docs/removed")
        self.assertIn("tasks", self.shell("python3 -I -B scripts/check.py", 1))

    def test_document_destinations_and_titles(self):
        doc = self.root / "docs" / "links.md"
        (doc.parent / "real page.md").write_text("# Welcome\n")
        doc.write_text(
            '[a](<real page.md> "title") [b](real%20page.md#section) '
            "[c](requirements.md 'single') [d](architecture.md (description)) "
            "[e](#local) [f](https://example.org/path?q=2) [g](<real page.md>)"
        )
        self.shell("python3 -I -B scripts/check.py")
        for target in ('gone.md "title"', "gone.md 'title'", "gone.md (title)", "<missing page.md>",
                       '<missing page.md> "title"', "gone.md#place", "gone%20page.md",
                       "<../../outside file.md>"):
            with self.subTest(target=target):
                doc.write_text(f"[missing]({target})")
                self.assertIn("Broken local link", self.shell("python3 -I -B scripts/check.py", 1))

    def test_symlinked_tests_root_or_ancestor_is_refused_before_import(self):
        tests = self.root / "tests"
        destination = self.root / "actual"
        tests.rename(destination)
        (destination / "test_guard.py").write_text(
            "from pathlib import Path\nPath('unexpected').touch()\n"
            "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n"
        )
        tests.symlink_to("actual", target_is_directory=True)
        self.assertIn("symbolic link", self.shell("python3 -I -B scripts/check.py", 1))
        self.assertFalse((self.root / "unexpected").exists())
        tests.unlink()
        (self.root / "checks").mkdir()
        destination.rename(self.root / "checks" / "nested")
        tests.symlink_to("checks", target_is_directory=True)
        config = self.root / "scaffold.toml"
        config.write_text(config.read_text().replace('tests = "tests"', 'tests = "tests/nested"'))
        self.assertIn("symbolic link", self.shell("python3 -I -B scripts/check.py", 1))
        self.assertFalse((self.root / "unexpected").exists())

    def test_nested_test_cannot_disappear(self):
        folder = self.root / "tests" / "features" / "notifications"
        folder.mkdir(parents=True)
        nested = folder / "test_delivery.py"
        failure = (
            "import unittest\nclass Delivery(unittest.TestCase):\n"
            "    def test_delivery(self): self.fail('message lost')\n"
        )
        nested.write_text(failure)
        for parent in (folder.parent, folder):
            output = self.shell("python3 -I -B scripts/check.py", 1)
            self.assertIn("features/notifications/test_delivery.py", output)
            self.assertIn("__init__.py", output)
            (parent / "__init__.py").touch()
        self.assertIn("message lost", self.shell("python3 -I -B scripts/check.py", 1))
        nested.write_text(failure.replace("self.fail('message lost')", "pass"))
        before = fingerprint(self.root)
        self.assertIn("Ran 5 tests", self.shell("python3 -I -B scripts/check.py"))
        self.assertEqual(before, fingerprint(self.root))

    def test_discovery_must_cover_each_test_file(self):
        tests = self.root / "tests"
        for name, source in (
            ("test_empty.py", "# No tests defined\n"),
            ("test_bad-name.py", "raise RuntimeError('unreachable')\n"),
            ("test_filtered.py", "def load_tests(loader, tests, pattern): return tests\n"),
        ):
            with self.subTest(name=name):
                path = tests / name
                path.write_text(source)
                self.assertIn(name, self.shell("python3 -I -B scripts/check.py", 1))
                path.unlink()
        folder = tests / "filtered"
        folder.mkdir()
        (folder / "__init__.py").write_text("def load_tests(loader, tests, pattern): return tests\n")
        (folder / "test_hidden.py").write_text(
            "import unittest\nclass Hidden(unittest.TestCase):\n    def test_hidden(self): self.fail()\n"
        )
        self.assertIn("filtered/test_hidden.py", self.shell("python3 -I -B scripts/check.py", 1))

    def test_published_template_matches_import_policies(self):
        config = tomllib.loads((self.root / "scaffold.toml").read_text())
        self.assertEqual(config["origin_version"], config["template_version"])
        self.assertEqual(config["template_version"], "0.1.2")
        self.assertEqual(config["manager_version"], __version__)
        self.assert_policy_files()

    def test_comment_in_reviewed_runner_requires_policy_change(self):
        with (self.root / "scripts" / "check.py").open("a") as file:
            file.write("\n# Only a comment\n")
        self.shell("python3 -I -B scripts/check.py")
        with self.assertRaisesRegex(AssertionError, "does not match scripts/check.py"):
            self.assert_policy_files()

    def test_designer_contracts_match_both_policies_and_actual_definitions(self):
        examples = Path(__file__).resolve().parents[1] / "examples" / "starter"
        design = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-B", examples / "design.py"],
            cwd=self.home, input=b'{"contracts":{}}', timeout=10,
        ))
        specs = {row["fid"]: row["spec"] for row in design["entries"]}
        report = scan(self.root)
        self.assertEqual(report["issues"], [])
        self.assertEqual(
            sorted((s["path"], s["name"], s["signature"]) for s in specs.values()),
            sorted((f["path"], f["name"], f["signature"]) for f in report["functions"]),
        )
        expected = {fid: contract_digest(spec) for fid, spec in specs.items()}
        for name in ("policy.json", "guide-policy.json"):
            policy = json.loads((examples / name).read_bytes())
            validate_cases(policy["contracts"], policy["cases"])
            self.assertEqual(policy["contracts"], expected, name)

    def assert_policy_files(self):
        examples = Path(__file__).resolve().parents[1] / "examples" / "starter"
        for policy in ("policy.json", "guide-policy.json"):
            cases = json.loads((examples / policy).read_bytes())["cases"]
            pinned = {c["path"]: c["expect"] for c in cases.values() if c["kind"] == "file"}
            self.assertEqual(set(pinned), {
                "scripts/check.py", "src/preflight.py", "tests/test_preflight.py",
                ".github/workflows/check.yml",
            })
            for name, expected in pinned.items():
                self.assertEqual(hashlib.sha256((self.root / name).read_bytes()).hexdigest(),
                                 expected, f"{policy} does not match {name}")
        replacement = cases["guide replacement"]
        readme = (self.root / "README.md").read_text()
        self.assertEqual(readme.count(replacement["before"]), 1)
        self.assertNotIn(replacement["after"], readme)

    def test_different_project_and_rehearsed_manual_upgrade(self):
        # This is a synthetic earlier copy, not a claim about a published release.
        for name in ("src/preflight.py", "tests/test_preflight.py"):
            (self.root / name).unlink()
        (self.root / "src/units.py").write_text("def grams(kg):\n    return kg * 1000\n")
        (self.root / "tests/test_units.py").write_text(
            "import unittest\nfrom units import grams\n"
            "class Units(unittest.TestCase):\n    def test_grams(self): self.assertEqual(grams(3), 3000)\n"
        )
        for name in (
            "README.md",
            "docs/requirements.md",
            "docs/architecture.md",
            "docs/tasks/README.md",
        ):
            (self.root / name).write_text("# Mass conversion\n\nConvert kilograms to grams.\n")
        settings = self.root / "scaffold.toml"
        current = tomllib.loads(settings.read_text())
        older = settings.read_text()
        for key in ("origin_version", "template_version", "manager_version"):
            older = older.replace(f'{key} = "{current[key]}"', f'{key} = "0.0.1"')
        settings.write_text(older + '\n[local]\nunits = "metric"\n')
        check = self.root / "scripts/check.py"
        check.write_text(check.read_text() + "\n# Simulated older release\n")
        old = self.home / "prior"
        shutil.copytree(self.root, old)
        before = fingerprint(old)
        self.assertIn("test_grams", self.shell("python3 -I -B scripts/check.py"))
        # Rehearse only reviewed changes. Do not copy other project files.
        shutil.copyfile(TEMPLATE / "scripts/check.py", check)
        settings.write_text(
            settings.read_text()
            .replace('template_version = "0.0.1"', f'template_version = "{current["template_version"]}"')
            .replace('manager_version = "0.0.1"', f'manager_version = "{current["manager_version"]}"')
        )
        self.assertIn("test_grams", self.shell("python3 -I -B scripts/check.py"))
        self.assertIn('origin_version = "0.0.1"', settings.read_text())
        self.assertIn('units = "metric"', settings.read_text())
        after = fingerprint(self.root)
        self.assertEqual(
            {p for p in set(before) | set(after) if before.get(p) != after.get(p)},
            {"scripts/check.py", "scaffold.toml"},
        )
        self.assertIn("test_grams", self.shell("python3 -I -B scripts/check.py", cwd=old))
        self.assertEqual(before, fingerprint(old))


if __name__ == "__main__":
    unittest.main(verbosity=2)
