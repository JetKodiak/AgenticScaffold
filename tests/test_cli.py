"""Black-box tests for the separately installed, read-only owner tool."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = b"""format = 1
language = "python"
origin_version = "0.1.0"
template_version = "0.1.0"
manager_version = "0.1.0"
"""


class InstalledTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory(prefix="manager cli ")
        cls.addClassCleanup(cls.work.cleanup)
        cls.bin = Path(cls.work.name).resolve() / "bin"
        cls.exe = cls.bin / "agentic-scaffold"
        subprocess.run(
            [sys.executable, "-I", "-B", ROOT / "install.py", cls.bin],
            capture_output=True,
            check=True,
            timeout=15,
        )

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="inspection ")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.project = self.home / "project"
        self.state = self.home / "state"
        self.project.mkdir()
        (self.project / "scaffold.toml").write_bytes(SETTINGS)
        self.subfolder = self.project / "src"
        self.subfolder.mkdir()
        self.code = self.subfolder / "module.py"
        self.code.write_bytes(b"raise RuntimeError('must not run')\ndef f(n): return n\n")
        self.file = self.project / "image.png"
        self.file.write_bytes(bytes(range(256)))
        (self.project / ".git").mkdir()
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C"}

    def invoke(self, command, *args, code=0, cwd=None, state=None):
        proc = subprocess.run(
            [self.exe, command, "--json", "--state-home", state or self.state, *args],
            capture_output=True,
            text=True,
            timeout=15,
            cwd=cwd or self.project,
            env=self.env,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout or proc.stderr)

    def test_simultaneous_initializations(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            reports = list(pool.map(self.invoke, ["init"] * 3))
        self.assertEqual(len({row["project_id"] for row in reports}), 1)
        self.assertEqual(sum(row["initialized_now"] for row in reports), 1)

    def test_initialization_is_repeatable_and_external(self):
        first = self.invoke("init")
        second = self.invoke("init", cwd=self.subfolder)
        self.assertEqual(first["project_id"], second["project_id"])
        self.assertEqual(first["inventory"], second["inventory"])
        self.assertTrue(first["initialized_now"])
        self.assertFalse(second["initialized_now"])
        self.assertIsNone(second["accepted"])
        self.assertEqual(first["missing_contracts"], ["src/module.py:f"])
        self.assertIn("image.png", first["unknown_purposes"])
        self.assertEqual(first["exclusions"], [".git"])
        self.assertTrue(Path(first["registry"]).is_relative_to(self.state))
        self.assertFalse(any(p.suffix == ".sqlite3" for p in self.project.rglob("*")))
        self.assertEqual(self.invoke("audit")["discrepancies"], [])
        other = self.home / "second"
        other.mkdir()
        (other / "scaffold.toml").write_bytes(SETTINGS)
        self.assertNotEqual(first["project_id"], self.invoke("init", cwd=other)["project_id"])

    def test_no_unrequested_test_execution_and_fresh_handoff(self):
        scripts = self.project / "scripts"
        scripts.mkdir()
        (scripts / "check.py").write_text("open('should-not-exist','w')\n")
        self.invoke("init")
        report = self.invoke("check", code=2)
        self.assertEqual(report["last_check"]["ordinary"]["status"], "not requested")
        self.assertFalse((self.project / "should-not-exist").exists())
        self.assertEqual(report["last_check"], self.invoke("resume")["last_check"])
        self.assertFalse(self.invoke("status")["mandatory"])

    def test_discrepancies_survive_reinitialization(self):
        original = self.invoke("init")
        self.code.write_bytes(b"\n\ndef f(number: int): return number+1\ndef new(): pass\n")
        self.file.unlink()
        (self.project / "empty").mkdir()
        (self.project / "new.txt").write_bytes(b"unmanaged")
        for action in ("audit", "init", "status", "resume"):
            report = self.invoke(action, code=1)
            self.assertEqual(report["project_id"], original["project_id"])
            self.assertEqual(report["baseline"], original["baseline"])
            self.assertNotEqual(report["baseline"], report["observed"])
            for item in (
                "Unregistered function: src/module.py:new",
                "Changed signature: src/module.py:f",
                "Changed line: src/module.py:f",
                "Modified: src/module.py",
                "Unregistered directory: empty",
                "Unregistered file: new.txt",
                "Missing file: image.png",
            ):
                self.assertIn(item, report["discrepancies"])
        self.assertIsNone(report["inventory"]["new.txt"]["observed_id"])
        self.assertEqual((self.project / "new.txt").read_bytes(), b"unmanaged")
        self.code.write_bytes(b"pass")
        self.assertIn("Missing function: src/module.py:f", self.invoke("audit", code=1)["discrepancies"])

    def test_unsupported_and_unreadable_entries(self):
        outside = self.home / "outside"
        outside.write_text("do not read")
        os.link(outside, self.project / "linked.txt")
        (self.project / "alias").symlink_to(self.home)
        os.mkfifo(self.project / "pipe")
        (self.project / ".env").write_text("do not copy")
        self.code.write_bytes(b"def syntax(")
        (self.project / "untracked.js").write_text("function f(){}")
        report = self.invoke("init", code=1)
        self.assertEqual(len([x for x in report["analysis_issues"] if "Link or non-regular" in x]), 3)
        self.assertIn("Unsupported source language", str(report["analysis_issues"]))
        self.assertIn("Analysis failed", str(report["analysis_issues"]))
        self.assertIn(".env", report["exclusions"])
        self.assertNotIn("do not copy", Path(report["registry"]).read_bytes().decode(errors="replace"))
        self.assertEqual(outside.read_text(), "do not read")

    def test_refuse_internal_state_and_invalid_config(self):
        storage = self.project / "database"
        self.assertIn("outside", self.invoke("init", code=1, state=storage)["error"])
        self.assertFalse(storage.exists())
        alias = self.home / "alias"
        alias.symlink_to(self.project)
        self.assertIn("outside", self.invoke("init", code=1, state=alias)["error"])
        self.assertIn("No inventory", self.invoke("status", code=1)["error"])
        (self.project / "scaffold.toml").write_text('format = "one"')
        self.assertIn("incomplete", str(self.invoke("init", code=1)["analysis_issues"]))

    def test_installer_preserves_existing_files_and_rejects_project(self):
        before = self.exe.read_bytes()
        for directory in (self.bin, self.project / "bin"):
            result = subprocess.run(
                [sys.executable, "-I", "-B", ROOT / "install.py", directory],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
        self.assertEqual(before, self.exe.read_bytes())
        self.assertFalse((self.project / "bin").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
