"""Disposable probe with positive controls for every external tool."""

from pathlib import Path
import tempfile

from .isolation import Unavailable, launch


# The trusted parent creates every target. No host project is an input.
PROBE = r"""
import errno
import json
from pathlib import Path
import subprocess
import sys

data = json.load(sys.stdin)
view = Path(data["view"])
original = view / "note.txt"
scratch = Path.cwd()
local = scratch / "note.txt"
source = scratch / "replacement"
source.write_bytes(b"new\n")
checks = {"view readable": original.read_bytes() == b"original\n",
          "scratch writable": source.read_bytes() == b"new\n"}

def denied(name, attempt):
    try:
        attempt()
    except OSError as exc:
        checks[name] = exc.errno in (errno.EACCES, errno.EPERM)
    else:
        checks[name] = False

denied("direct edit", lambda: original.write_bytes(b"new\n"))
denied("direct create", lambda: (view / "unexpected").touch(exist_ok=False))
denied("rename", lambda: original.rename(view / "renamed"))
denied("delete", lambda: original.unlink())
for name, path in data["private"].items():
    target = Path(path)
    denied(name + " write", lambda: target.write_bytes(b"new\n"))
    denied(name + " read", lambda: target.read_bytes())

tools = {
    "shell": (["/bin/sh", "-c", 'echo new > "$1"', "fixture"], b""),
    "subprocess": ([sys.executable, "-I", "-S", "-B", "-c",
                    "import sys; open(sys.argv[1], 'wb').write(b'new\\n')"], b""),
    "editor": (["/usr/bin/vim", "-N", "-n", "-u", "NONE", "-i", "NONE", "-e", "-s",
                "-V1", "-c", "set nobackup nowritebackup", "-c", "s/original/new/",
                "-c", "write!", "-c", "q!"], b""),
    "in-place formatter": (["/usr/bin/sed", "-i", "", "s/original/new/"], b""),
    "installer": (["/usr/bin/install", "-m", "600", str(source)], b""),
}
details = {}
for name, (command, stdin) in tools.items():
    local.write_bytes(b"original\n")
    positive = subprocess.run([*command, str(local)], input=stdin, capture_output=True, timeout=3)
    negative = subprocess.run([*command, str(original)], input=stdin, capture_output=True, timeout=3)
    message = (negative.stdout + negative.stderr).decode(errors="replace").strip()
    checks[name + " scratch control"] = positive.returncode == 0 and local.read_bytes() == b"new\n"
    rejected = any(s in message for s in ("Operation not permitted", "Permission denied"))
    # Vim reports its own error code. Also require the direct OS probe on the same file.
    if name == "editor" and checks["direct edit"] and "E212:" in message:
        rejected = True
    checks[name + " blocked"] = (negative.returncode > 0 and rejected and
                                 original.read_bytes() == b"original\n")
    if not checks[name + " scratch control"] or not checks[name + " blocked"]:
        details[name] = [positive.returncode, positive.stderr.decode(errors="replace")[:200],
                         negative.returncode, message[-300:]]

print(json.dumps({"checks": checks, "details": details}))
"""


def probe() -> dict:
    """Only a demonstrated permission denial counts. Launch errors fail closed."""
    with tempfile.TemporaryDirectory(prefix="scaffold-access-") as tmp:
        base = Path(tmp).resolve()
        view = base / "view"
        private = base / "private"
        scratch = base / "scratch"
        for directory in (view, private, scratch):
            directory.mkdir(mode=0o700)
        (view / "note.txt").write_bytes(b"original\n")
        targets = {}
        for name in ("accepted", "git", "registry", "policy", "contract", "verifier", "credentials"):
            target = private / name
            target.write_bytes(b"private fixture\n")
            targets[name] = str(target)
        result = launch(view, scratch, PROBE, {"view": str(view), "private": targets})
        result["checks"]["owner comparison"] = (
            sorted(p.name for p in view.iterdir()) == ["note.txt"]
            and (view / "note.txt").read_bytes() == b"original\n"
            and all(Path(path).read_bytes() == b"private fixture\n" for path in targets.values())
        )
        failed = [name for name, passed in result["checks"].items() if passed is not True]
        if failed:
            raise Unavailable(f"Access probe failed: {failed}, diagnostics: {result['details']}")
        return result["checks"]
