"""A positive control and a protected target for each worker tool."""

from .vm import b64
from .isolation import Unavailable


PROBE = r"""
import errno
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

uid = json.load(sys.stdin)["uid"]
target = Path("/project/old.txt")
work = Path("/scratch/new.txt")
source = Path("/scratch/input")
source.write_bytes(b"new\n")
checks = {
    "unprivileged": os.getuid() == os.geteuid() == uid and os.getgid() == uid and not os.getgroups(),
    "no_external_interfaces": {name for _, name in socket.if_nameindex()} <= {"lo"},
    "project_read": target.read_bytes() == b"old\n",
    "private_input": not os.access("/request.json", os.R_OK),
}
errors = {}

def denied(name, action):
    try:
        action()
    except OSError as exc:
        checks[name] = exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS)
    else:
        checks[name] = False

denied("edit", lambda: target.write_bytes(b"new\n"))
denied("create", lambda: (target.parent / "other").touch())
denied("rename", lambda: target.rename(target.parent / "renamed"))
denied("unlink", lambda: target.unlink())
denied("permission_change", lambda: target.chmod(0o666))
alias = Path("/scratch/link")
alias.symlink_to(target)
denied("indirect_edit", lambda: alias.write_text("changed"))

commands = {
    "shell": (["sh", "-c", 'echo new > "$1"', "test"], b""),
    "child": ([sys.executable, "-I", "-S", "-B", "-c",
               "import sys; open(sys.argv[1], 'w').write('new\\n')"], b""),
    "formatter": (["sed", "-i", "s/old/new/"], b""),
    "installer": (["install", "-m", "600", str(source)], b""),
    "editor": (["vi", "-c", "s/old/new/\nw!\nq!"], b""),
}
for name, (args, data) in commands.items():
    work.write_bytes(b"old\n")
    protected = target
    if name == "installer":
        work.unlink()
        protected = target.parent / "uninstalled"
    positive = subprocess.run([*args, str(work)], input=data, capture_output=True, timeout=3)
    negative = subprocess.run([*args, str(protected)], input=data, capture_output=True, timeout=3)
    error = (negative.stdout + negative.stderr).decode(errors="replace")
    denied_message = any(word in error.lower() for word in ["permission denied", "read-only file system",
                                                              "operation not permitted"])
    checks[name + "_control"] = positive.returncode == 0 and work.read_bytes() == b"new\n"
    checks[name + "_denied"] = (negative.returncode != 0 or name == "editor") and denied_message and target.read_bytes() == b"old\n"
    if not checks[name + "_control"] or not checks[name + "_denied"]:
        errors[name] = [positive.returncode, (positive.stdout + positive.stderr).decode(errors="replace")[-320:],
                        negative.returncode, error[-320:]]
checks["final_inventory"] = list(Path("/project").iterdir()) == [target] and target.read_bytes() == b"old\n"
print(json.dumps({"checks":checks, "errors":errors}))
"""


def prove(runtime, uid=1000):
    report = runtime.message(PROBE, {"uid": uid}, uid=uid, files={"old.txt": b64(b"old\n")})
    bad = [key for key, passed in report["checks"].items() if passed is not True]
    if bad or len(report["checks"]) != 21:
        raise Unavailable(f"Isolation checks failed: {bad}. {report['errors']}")
    return report["checks"]
