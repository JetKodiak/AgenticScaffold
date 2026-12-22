"""Compare this local installation with its source, worker image and documentation."""

import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin"
sys.path.insert(0, str(ROOT / "src"))
from agentic_scaffold import __version__
from agentic_scaffold.enrollment import release
from agentic_scaffold.model import fingerprint


def worker_file(raw, wanted):
    offset = 0
    while raw[offset : offset + 6] == b"070701":
        header = raw[offset : offset + 110]
        length = int(header[54:62], 16)
        size = int(header[94:102], 16)
        name = raw[offset + 110 : offset + 110 + size - 1].decode()
        start = (offset + 110 + size + 3) & ~3
        if name == wanted:
            return raw[start : start + length]
        offset = (start + length + 3) & ~3
    raise ValueError(f"Missing worker file {wanted}")


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify():
    exe = BIN / "agentic-scaffold"
    version = subprocess.check_output([exe, "--version"], text=True, timeout=10).strip()
    if version != __version__:
        raise ValueError("Wrong command version")
    source = ROOT / "src"
    expected = {item.relative_to(source).as_posix(): item.read_bytes() for item in source.rglob("*.py")}
    with zipfile.ZipFile(exe) as app:
        if sorted(app.namelist()) != sorted(expected):
            raise ValueError("Unexpected executable contents")
        for name, content in expected.items():
            if app.read(name) != content:
                raise ValueError(f"Installed code differs: {name}")
    image = BIN / "worker"
    manifest = json.loads((image / "manifest.json").read_bytes())
    if set(manifest) != {"launch", "Image", "base.cpio.gz"}:
        raise ValueError("Incomplete worker manifest")
    for name, checksum in manifest.items():
        if sha(image / name) != checksum:
            raise ValueError(f"Damaged worker file {name}")
    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--strict", image / "launch"], check=True, timeout=20
    )
    raw = gzip.decompress((image / "base.cpio.gz").read_bytes())
    if worker_file(raw, "controller.py") != (ROOT / "worker/controller.py").read_bytes():
        raise ValueError("Guest controller differs from source")
    links = 0
    for file in ROOT.glob("*.md"):
        for link in re.findall(r"\]\(([^\s)]+)\)", file.read_text(encoding="utf-8")):
            name = link.split("#", 1)[0]
            if not name or name.startswith(("http:", "https:")):
                continue
            target = (ROOT / name).resolve()
            if not target.is_relative_to(ROOT) or not target.exists():
                raise ValueError(f"Broken local link in {file.name}: {link}")
            links += 1
    print(
        json.dumps(
            {
                "release": release(),
                "installed": sha(exe),
                "modules": len(expected),
                "worker": fingerprint(manifest),
                "local_links": links,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    verify()
