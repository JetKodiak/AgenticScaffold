"""Restrict disposable macOS proof clients. Never enable production writes here."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


class Unavailable(Exception):
    """A required check could not be performed."""


SANDBOX = Path("/usr/bin/sandbox-exec")
PYTHON = Path(sys.executable).resolve()

# Parameterized paths avoid interpreting a project name as sandbox syntax.
PROFILE = r"""
(version 1)
(deny default)
(import "dyld-support.sb")
(allow process-exec)
(allow process-fork)
(allow sysctl-read)
(allow file-read-metadata)
(allow file-read* file-map-executable
    (subpath "/System/Library")
    (subpath "/usr/lib")
    (subpath "/usr/share")
    (subpath "/bin")
    (subpath "/usr/bin")
    (literal "/dev/null")
    (literal "/dev/urandom")
    (literal "/dev/random")
    (literal "/dev/fd")
    (literal "/private/etc/localtime")
    (literal (param "PYTHON"))
    (subpath (param "RUNTIME"))
    (subpath (param "VIEW"))
    (subpath (param "SCRATCH")))
(allow file-write* (subpath (param "SCRATCH")) (literal "/dev/null"))
"""


def launch(view: Path, scratch: Path, code: str, payload: dict, *, timeout: int = 12):
    """Give one worker a private request pipe, a read-only view and its own scratch."""
    if sys.platform != "darwin" or not SANDBOX.is_file():
        raise Unavailable("This proof requires macOS sandbox-exec")
    params = {
        "VIEW": view.resolve(strict=True),
        "SCRATCH": scratch.resolve(strict=True),
        "PYTHON": PYTHON,
        "RUNTIME": Path(sys.base_prefix).resolve(strict=True),
    }
    if params["VIEW"].is_relative_to(params["SCRATCH"]) or params["SCRATCH"].is_relative_to(
        params["VIEW"]
    ):
        raise Unavailable("Scratch and project must be separate")
    command = [str(SANDBOX)]
    for key, value in params.items():
        command.extend(["-D", f"{key}={value}"])
    command.extend(["-p", PROFILE, str(PYTHON), "-I", "-S", "-B", "-c", code])
    env = {"HOME": str(scratch), "TMPDIR": str(scratch), "PATH": "/usr/bin:/bin", "LC_ALL": "C"}
    try:
        proc = subprocess.run(
            command,
            input=json.dumps(payload).encode(),
            capture_output=True,
            env=env,
            cwd=scratch,
            timeout=timeout,
            start_new_session=True,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Unavailable(f"Worker could not finish: {type(exc).__name__}") from exc
    if proc.returncode:
        message = proc.stderr[:700].decode(errors="replace").strip()
        raise Unavailable(f"Worker exited with {proc.returncode}: {message}")
    try:
        return json.loads(proc.stdout)
    except (UnicodeError, ValueError) as exc:
        raise Unavailable("Worker did not return a single JSON response") from exc
