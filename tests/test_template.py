"""Black-box template release checks. Point AGENTIC_TEMPLATE at a trusted checkout."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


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
        settings.write_text(
            settings.read_text().replace("0.1.0", "0.0.1") + '\n[local]\nunits = "metric"\n'
        )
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
            .replace('template_version = "0.0.1"', 'template_version = "0.1.0"')
            .replace('manager_version = "0.0.1"', 'manager_version = "0.1.0"')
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
