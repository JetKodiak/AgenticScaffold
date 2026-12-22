"""Build a pinned, RAM-only ARM worker on an Apple silicon Mac."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import platform
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from agentic_scaffold.ramdisk import archive

BASE = "https://dl-cdn.alpinelinux.org/alpine/v3.23/main/aarch64/"
INIT = b"""#!/bin/sh
export PATH=/usr/bin:/bin
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox insmod /rng-core.ko
/bin/busybox insmod /virtio-rng.ko
/bin/busybox chmod 0700 /dev/console /dev/hvc0
/usr/bin/python3 -I -S -B /controller.py
/bin/busybox poweroff -f
"""
TOOLS = (
    "sh",
    "cat",
    "chmod",
    "cp",
    "head",
    "id",
    "install",
    "ls",
    "mkdir",
    "mv",
    "rm",
    "sed",
    "sleep",
    "sort",
    "stat",
    "tail",
    "touch",
    "vi",
    "wc",
    "grep",
    "find",
    "env",
    "test",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def get_package(cache, name, checksum, offline):
    package = cache / name
    if not package.exists() and not offline:
        with urllib.request.urlopen(BASE + name, timeout=90) as response:
            raw = response.read(64 * 1024 * 1024)
        if sha(raw) != checksum:
            raise ValueError(f"Release checksum mismatch: {name}")
        with package.open("xb") as dest:
            dest.write(raw)
    if sha(package.read_bytes()) != checksum:
        raise ValueError(f"Unexpected package: {name}")
    return package


def make_image(cache, offline=False):
    entries = {}
    for name in (
        "dev",
        "proc",
        "etc",
        "bin",
        "lib",
        "usr",
        "usr/lib",
        "usr/bin",
        "project",
        "scratch",
        "tmp",
    ):
        entries[name] = (stat.S_IFDIR | 0o755, b"")
    entries["dev/console"] = (stat.S_IFCHR | 0o600, b"")
    entries["etc/passwd"] = (
        stat.S_IFREG | 0o444,
        b"root:x:0:0:root:/:/bin/sh\nworker:x:1000:1000:worker:/scratch:/bin/sh\n",
    )
    entries["etc/group"] = (stat.S_IFREG | 0o444, b"root:x:0:\nworker:x:1000:\n")
    entries["init"] = (stat.S_IFREG | 0o500, INIT)
    entries["controller.py"] = (stat.S_IFREG | 0o400, (HERE / "controller.py").read_bytes())
    for name in TOOLS:
        entries["bin/" + name] = (stat.S_IFLNK | 0o777, b"busybox")
    kernel = None
    for name, sha256 in json.loads((HERE / "packages.json").read_text()).items():
        package = get_package(cache, name, sha256, offline)
        with tarfile.open(package, ignore_zeros=True) as contents:
            for info in contents:
                file = info.name
                if file == "boot/vmlinuz-virt":
                    packed = contents.extractfile(info).read()
                    offset, size = struct.unpack_from("<II", packed, 8)
                    kernel = zlib.decompress(packed[offset : offset + size], 31)
                    if kernel[56:60] != b"ARMd":
                        raise ValueError("Expected an ARM64 Linux image")
                elif file.endswith(("/virtio-rng.ko.gz", "/rng-core.ko.gz")):
                    entries[Path(file).stem] = (
                        stat.S_IFREG | 0o400,
                        gzip.decompress(contents.extractfile(info).read()),
                    )
                elif (
                    file.startswith(("usr/lib/", "lib/", "usr/share/terminfo/"))
                    or file == "bin/busybox"
                    or file.startswith("usr/bin/python")
                ):
                    if (
                        file.startswith("lib/modules/")
                        or "__pycache__" in file
                        or file.endswith(".pyc")
                    ):
                        continue
                    if info.isdir():
                        entries[file] = (stat.S_IFDIR | 0o755, b"")
                    elif info.issym():
                        entries[file] = (stat.S_IFLNK | 0o777, info.linkname.encode())
                    elif info.isfile() or info.islnk():
                        entries[file] = (
                            stat.S_IFREG | (0o555 if info.mode & 0o111 else 0o444),
                            contents.extractfile(info).read(),
                        )
    for file in list(entries):
        for folder in Path(file).parents:
            if str(folder) != ".":
                entries.setdefault(str(folder), (stat.S_IFDIR | 0o755, b""))
    if (
        not kernel
        or not {"bin/busybox", "usr/bin/python3", "rng-core.ko", "virtio-rng.ko"} <= entries.keys()
    ):
        raise ValueError("Incomplete worker runtime")
    ramdisk = archive((name, *entries[name]) for name in sorted(entries))
    return kernel, gzip.compress(ramdisk, compresslevel=4, mtime=0)


def build(target, cache, offline):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise SystemExit("The VM launcher requires an Apple silicon Mac.")
    if target.exists() or target.is_symlink():
        raise SystemExit(f"Destination already exists. Preserved {target}")
    if any(
        (parent / "scaffold.toml").exists()
        for parent in (target, cache, *target.parents, *cache.parents)
    ):
        raise SystemExit("Build the worker outside the project")
    cache.mkdir(parents=True, mode=0o700, exist_ok=True)
    kernel, image = make_image(cache, offline)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as raw:
        tmp = Path(raw)
        launcher = tmp / "launch"
        subprocess.run(
            [
                "/usr/bin/xcrun",
                "swiftc",
                "-module-cache-path",
                str(cache / "swift-cache"),
                "-o",
                launcher,
                HERE / "Host.swift",
            ],
            check=True,
            timeout=180,
        )
        subprocess.run(
            [
                "/usr/bin/codesign",
                "--sign",
                "-",
                "--force",
                "--entitlements",
                HERE / "virtualization.plist",
                launcher,
            ],
            check=True,
            timeout=30,
        )
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", launcher], check=True, timeout=30)
        (tmp / "Image").write_bytes(kernel)
        (tmp / "base.cpio.gz").write_bytes(image)
        hashes = {name: sha((tmp / name).read_bytes()) for name in ("launch", "Image", "base.cpio.gz")}
        (tmp / "manifest.json").write_text(json.dumps(hashes, sort_keys=True) + "\n")
        tmp.rename(target)
    print(f"Built {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    build(args.destination.resolve(), args.cache.resolve(), args.offline)
