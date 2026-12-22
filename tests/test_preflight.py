"""Ordinary tests for the replaceable example in src/preflight.py."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


EXAMPLE = Path(__file__).resolve().parents[1] / "src" / "preflight.py"


class PreflightTests(unittest.TestCase):
    def run_example(self, *outcomes):
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [sys.executable, "-I", "-B", str(EXAMPLE), *outcomes],
                cwd=work,
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(list(Path(work).iterdir()), [])
            return result

    def test_already_satisfied(self):
        before = EXAMPLE.read_bytes()
        result = self.run_example("pass", "pass")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "Already satisfied. Leave the program unchanged.")
        self.assertEqual(EXAMPLE.read_bytes(), before)

    def test_partial_and_missing(self):
        for results, message in [
            (("fail", "pass"), "Partially satisfied."),
            (("fail", "fail"), "Reproduced failure."),
        ]:
            with self.subTest(results=results):
                result = self.run_example(*results)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertTrue(result.stdout.startswith(message), result.stdout)

    def test_missing_evidence_prevents_closure(self):
        for known in ["pass", "fail"]:
            result = self.run_example(known, "unknown")
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("Unverified", result.stdout)

    def test_empty_or_invalid_input_is_an_error(self):
        for args in [(), ("passed",), ("pass", "skip")]:
            with self.subTest(args=args):
                self.assertEqual(self.run_example(*args).returncode, 2)
