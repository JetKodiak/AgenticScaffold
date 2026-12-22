"""PID 1 starts this controller. The child gets no shell on the host."""

import base64
import hashlib
import json
import os
from pathlib import Path
import resource
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path("/project")
SCRATCH = Path("/scratch")
LIMIT = 32 * 1024 * 1024


def local(root, key):
    if not key or any(part in {"", ".", ".."} for part in key.split("/")):
        raise ValueError("Invalid relative name")
    return root / key


def bounds():
    for kind, limit in (
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_NOFILE, 128),
        (resource.RLIMIT_FSIZE, LIMIT),
        (resource.RLIMIT_NPROC, 40),
        (resource.RLIMIT_CPU, 12),
        (resource.RLIMIT_AS, 256 * 1024 * 1024),
    ):
        resource.setrlimit(kind, (limit, limit))


def project(files):
    for name, value in sorted(files.items()):
        dest = local(ROOT, name)
        if value is None:
            dest.mkdir(mode=0o555)
        else:
            with dest.open("xb") as output:
                output.write(base64.b64decode(value, validate=True))
            dest.chmod(0o444)
    ROOT.chmod(0o555)


def capture(names):
    saved = {}
    for name in names:
        if "/" in name:
            raise ValueError("Capture only direct children of scratch")
        file = local(SCRATCH, name)
        fd = os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
                raise ValueError("Unexpected scratch object")
            saved[name] = base64.b64encode(stream.read(65537)).decode()
    return saved


def run(job):
    project(job["files"])
    uid = job["uid"]
    if type(uid) is not int or not 1000 <= uid <= 60000:
        raise ValueError("Invalid worker number")
    os.chown(SCRATCH, uid, uid)
    SCRATCH.chmod(0o700)
    for name, data in job["scratch"].items():
        if "/" in name:
            raise ValueError("Initial scratch files must have simple names")
        output = local(SCRATCH, name)
        output.write_bytes(base64.b64decode(data, validate=True))
        os.chown(output, uid, uid)
    Path("/client.py").write_text(job["program"], encoding="utf-8")
    Path("/client.py").chmod(0o444)
    env = {"HOME": str(SCRATCH), "TMPDIR": str(SCRATCH), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
    with tempfile.TemporaryFile(dir="/") as out, tempfile.TemporaryFile(dir="/") as err:
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "/client.py"],
            input=json.dumps(job["input"]).encode("ascii"),
            env=env,
            cwd=ROOT,
            stdout=out,
            stderr=err,
            timeout=18,
            user=uid,
            group=uid,
            extra_groups=[],
            start_new_session=True,
            preexec_fn=bounds,
        )
        out.seek(0)
        err.seek(0)
        data = out.read(LIMIT + 1)
        if len(data) >= LIMIT:
            raise ValueError("Response too large")
        return {
            "returncode": proc.returncode,
            "stdout": data.decode("utf-8", errors="strict"),
            "stderr": err.read(4096).decode("utf-8", errors="replace"),
            "capture": capture(job["capture"]),
        }


def main():
    job = json.loads(Path("/request.json").read_bytes())
    try:
        reply = run(job)
    except Exception as exc:
        reply = {"error": f"{type(exc).__name__}: {str(exc)[:512]}"}
    raw = json.dumps(reply, ensure_ascii=True, separators=(",", ":")).encode()
    checksum = hashlib.sha256(raw).hexdigest()
    print("AS2", job["nonce"], checksum, raw.decode("ascii"), flush=True)
    # Let the virtual console drain before PID 1 powers off.
    time.sleep(0.03)


if __name__ == "__main__":
    main()
