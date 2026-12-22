"""One-way jobs for an Apple silicon Linux VM with no network or shared filesystem."""

from __future__ import annotations

import base64
import gzip
import json
import math
import os
from pathlib import Path
import platform
import selectors
import stat
import subprocess
import tempfile
import time
import uuid

from .isolation import Unavailable
from .model import Rejected, digest, encode, fingerprint, path, require
from .ramdisk import job_archive


MAX_INPUT = 72 * 1024 * 1024
MAX_OUTPUT = 40 * 1024 * 1024


def parse_json(raw):
    def mapping(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate JSON field")
        return result

    def invalid(_value):
        raise Rejected("Non-finite number")

    def number(value):
        result = float(value)
        require(math.isfinite(result), "Non-finite number")
        return result

    try:
        return json.loads(raw, object_pairs_hook=mapping, parse_constant=invalid, parse_float=number)
    except (ValueError, RecursionError, TypeError) as exc:
        raise Rejected("Expected one valid JSON message") from exc


def b64(data):
    return base64.b64encode(data).decode("ascii")


def verify_private(root):
    info = root.lstat()
    require(
        stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
        f"Expected an owner-only directory: {root}",
    )


def read_owned(file, limit):
    info = file.lstat()
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and info.st_uid == os.getuid()
        and not info.st_mode & 0o022
        and info.st_size <= limit,
        f"Unsafe or oversized owner file: {file}",
    )
    fd = os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(os.path.samestat(info, os.fstat(fd)), "Owner file changed during open")
        data = stream.read(limit + 1)
        final = os.fstat(fd)
        require(
            final.st_nlink == 1
            and len(data) == info.st_size
            and info.st_ctime_ns == final.st_ctime_ns
            and info.st_mtime_ns == final.st_mtime_ns,
            f"Owner file changed during read: {file}",
        )
    return data


def collect(command, timeout):
    """Bound both time and bytes. A killed launcher cannot leave a VM process serving requests."""
    deadline = time.monotonic() + timeout
    output = bytearray()
    with (
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env={"PATH": "/usr/bin:/bin"},
            start_new_session=True,
        ) as child,
        selectors.DefaultSelector() as ready,
    ):
        try:
            ready.register(child.stdout, selectors.EVENT_READ)
            while ready.select(max(0, deadline - time.monotonic())):
                piece = os.read(child.stdout.fileno(), 65536)
                if not piece:
                    break
                output.extend(piece)
                if len(output) > MAX_OUTPUT:
                    raise Unavailable("Worker response exceeded 40 MiB")
                if time.monotonic() > deadline:
                    raise Unavailable("Worker exceeded its time limit")
            else:
                raise Unavailable("Timed out waiting for a worker")
            result = child.wait(timeout=max(0, deadline - time.monotonic()))
            if result:
                raise Unavailable(
                    f"VM launcher exited {result}: {output[:600].decode(errors='replace')}"
                )
        except subprocess.TimeoutExpired as exc:
            raise Unavailable("Worker shutdown timed out") from exc
        finally:
            if child.poll() is None:
                child.kill()
    return bytes(output)


class Runtime:
    def __init__(self, directory, expected=None):
        if platform.system() != "Darwin" or platform.machine() != "arm64":
            raise Unavailable("The isolated writer requires an Apple silicon Mac")
        self.root = Path(directory).absolute()
        if not self.root.is_dir():
            raise Unavailable(
                f"Missing isolated runtime at {self.root}. Host inspection remains available."
            )
        verify_private(self.root)
        self.manifest = parse_json(read_owned(self.root / "manifest.json", 4096))
        require(
            isinstance(self.manifest, dict)
            and set(self.manifest) == {"Image", "base.cpio.gz", "launch"},
            "Incomplete runtime manifest",
        )
        self.identity = fingerprint(self.manifest)
        if expected is not None:
            require(self.identity == expected, "Worker release differs from the enrolled runtime")
        self.validate()

    def validate(self):
        verify_private(self.root)
        for name, expected in self.manifest.items():
            value = read_owned(self.root / name, 96 * 1024 * 1024)
            require(digest(value) == expected, f"Worker file differs from the release: {name}")

    def run(self, program, payload, *, files=None, uid=1000, scratch=None, capture=(), timeout=25):
        self.validate()
        nonce = uuid.uuid4().hex
        for name in files or {}:
            path(name)
        job = encode(
            {
                "nonce": nonce,
                "program": program,
                "input": payload,
                "uid": uid,
                "files": files or {},
                "scratch": scratch or {},
                "capture": list(capture),
            }
        ).encode()
        require(len(job) <= MAX_INPUT, "Combined assignment exceeds 72 MiB")
        with tempfile.TemporaryDirectory(prefix="as-worker-", dir="/private/tmp") as tmp:
            ramdisk = Path(tmp) / "job.cpio.gz"
            base = (self.root / "base.cpio.gz").read_bytes()
            with ramdisk.open("xb") as stream:
                stream.write(base)
                stream.write(b"\x00" * (-len(base) % 4))
                stream.write(gzip.compress(job_archive(job), compresslevel=1, mtime=0))
            stdout = collect([self.root / "launch", self.root / "Image", ramdisk], timeout)
        prefix = b"AS2 " + nonce.encode() + b" "
        replies = [line[len(prefix) :] for line in stdout.splitlines() if line.startswith(prefix)]
        if len(replies) != 1:
            raise Unavailable(
                f"Expected one VM response, got {len(replies)}. Boot log: {stdout[:400]!r}"
            )
        checksum, _, raw = replies[0].partition(b" ")
        if checksum != digest(raw).encode():
            raise Unavailable("Truncated or damaged VM response")
        answer = parse_json(raw)
        if "error" in answer:
            raise Unavailable(f"Guest controller: {answer['error']}")
        return answer

    def message(self, program, payload, **options):
        answer = self.run(program, payload, **options)
        if answer["returncode"] != 0:
            raise Rejected(f"Worker exited {answer['returncode']}: {answer['stderr'][:512]}")
        return parse_json(answer["stdout"])
