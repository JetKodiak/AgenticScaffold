"""Run a trusted project's ordinary checks in a fresh copy, after the access probe."""

import os
from pathlib import Path
import stat
import tempfile

from .access import probe
from .inventory import scan
from .isolation import Unavailable, launch
from .model import digest, path, require


RUN = r"""
import json
from pathlib import Path
import subprocess
import sys

root = Path(json.load(sys.stdin)["view"])
with open("result.txt", "wb") as output:
    child = subprocess.run(
        [sys.executable, "-I", "-B", "scripts/check.py"], cwd=root, stdout=output,
        stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=45,
    )
    size = output.tell()
with open("result.txt", "rb") as output:
    output.seek(max(size - 8000, 0))
    tail = output.read(8000).decode(errors="replace")
print(json.dumps({"returncode": child.returncode, "output_tail": tail}))
"""


def _read_file(project, name, entry):
    """Use directory descriptors so a swapped ancestor cannot redirect the copy."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(project, flags)
    try:
        *folders, leaf = path(name).split("/")
        for folder in folders:
            child = os.open(folder, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Project entry changed type")
            data = source.read(entry["bytes"] + 1)
        require(digest(data) == entry["hash"], f"Changed during copy: {name}")
        return data
    finally:
        os.close(directory)


def ordinary_check(project, snapshot):
    tree = snapshot["inventory"]
    if snapshot["issues"]:
        raise Unavailable("Resolve inventory or analysis issues before running project tests")
    if "scripts/check.py" not in tree:
        raise Unavailable("No scripts/check.py in the inspected revision")
    if sum(entry.get("bytes", 0) for entry in tree.values()) > 64 * 1024 * 1024:
        raise Unavailable("The test-copy limit is 64 MiB")
    probe()
    with tempfile.TemporaryDirectory(prefix="scaffold-ordinary-") as tmp:
        home = Path(tmp).resolve()
        view, scratch = home / "view", home / "scratch"
        view.mkdir(mode=0o700)
        scratch.mkdir(mode=0o700)
        for name, entry in sorted(tree.items()):
            target = view / path(name)
            if entry["kind"] == "directory":
                target.mkdir(mode=0o700)
            else:
                data = _read_file(project, name, entry)
                with target.open("xb") as dest:
                    dest.write(data)
        require(scan(view)["fingerprint"] == snapshot["fingerprint"], "Candidate copy differs")
        result = launch(view, scratch, RUN, {"view": str(view)}, timeout=55)
        require(scan(view)["fingerprint"] == snapshot["fingerprint"], "Test copy changed")
        require(scan(project)["fingerprint"] == snapshot["fingerprint"], "Source changed during check")
        return {
            "status": "passed" if result["returncode"] == 0 else "failed",
            "command": "python3 -I -B scripts/check.py",
            **result,
        }
