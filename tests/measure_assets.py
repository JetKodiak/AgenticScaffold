"""Optional storage trial. Generates an 8 MiB binary fixture and one small edit."""

import json
from pathlib import Path
import random
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_writer import TASK, Writer, change, check_bytes, complete


def measure(root):
    return {
        "registry_and_blobs": (root / "private.sqlite3").stat().st_size,
        "working_copies": sum(f.stat().st_size for f in (root / "exports").rglob("*") if f.is_file()),
        "git": sum(f.stat().st_size for f in (root / "collaboration.git").rglob("*") if f.is_file()),
    }


def trial():
    with tempfile.TemporaryDirectory(prefix="asset-trial-") as tmp:
        location = Path(tmp).resolve()
        root = location / "storage"
        original = random.Random(41).randbytes(8 * 1024 * 1024)
        changed = bytes([original[0] ^ 1]) + original[1:]
        with Writer(root, check_bytes, create=TASK) as writer:
            observations = {"unit": "logical bytes", "empty": measure(root)}
            complete(writer, change("create", "a", original))
            observations["first"] = measure(root)
            complete(writer, change("edit", "a", changed))
            observations["one_byte_edit"] = measure(root)
            complete(writer, change("restore", "a", from_revision=1, from_path="a"))
            observations["restore"] = measure(root)
            if writer.log.db.execute("SELECT COUNT(*) FROM objects").fetchone()[0] != 2:
                raise RuntimeError("Restoring a version duplicated stored contents")
            for revision, expected in enumerate((original, changed, original), start=1):
                if (writer.publication.worktree(revision) / "a").read_bytes() != expected:
                    raise RuntimeError(f"Revision {revision} differs from the intended binary")
            return observations


if __name__ == "__main__":
    print(json.dumps(trial(), indent=2))
