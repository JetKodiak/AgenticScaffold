"""The owner command and the VM image can be installed separately."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_files


class Locations(unittest.TestCase):
    def test_manager_documentation_links(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            guide = root / "HELP.md"
            (root / "real file.md").touch()
            guide.write_text('[a](<real file.md> "Read this") [b](real%20file.md#setup) [c](#local)')
            self.assertEqual(release_files.document_links(root), 2)
            for broken in ('gone.md "missing"', "<gone file.md>", "../external"):
                guide.write_text(f"[link]({broken})")
                with self.assertRaisesRegex(ValueError, "Broken local link"):
                    release_files.document_links(root)

    def test_defaults_and_external_installations(self):
        with tempfile.TemporaryDirectory(prefix="owner tools ") as folder:
            root = Path(folder).resolve()
            exe, worker = root / "command" / "agentic-scaffold", root / "isolated worker"
            other = release_files.ROOT / "bin"
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(release_files.build_paths(), (other / "agentic-scaffold", other / "worker"))
                os.environ["AGENTIC_BIN"] = str(exe)
                self.assertEqual(release_files.build_paths(), (exe, exe.parent / "worker"))
                os.environ["AGENTIC_WORKER"] = str(worker)
                self.assertEqual(release_files.build_paths(), (exe, worker))
                del os.environ["AGENTIC_BIN"]
                self.assertEqual(release_files.build_paths(), (other / "agentic-scaffold", worker))


if __name__ == "__main__":
    unittest.main()
