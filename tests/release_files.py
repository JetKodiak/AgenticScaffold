"""Compare this local installation with its source, worker image and documentation."""

import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from agentic_scaffold import __version__
from agentic_scaffold.enrollment import release
from agentic_scaffold.model import fingerprint


INLINE_LINK = re.compile(
    r"""\]\(\s*(?:<([^<>\r\n]+)>|((?:\\[^\n]|[^\s()<>\\]|\([^()\n]*\))+))"""
    r"""(?:\s+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\([^()]*\)))?\s*\)"""
)


def document_links(root):
    links = 0
    for file in root.glob("*.md"):
        for angle, bare in INLINE_LINK.findall(file.read_text(encoding="utf-8")):
            link = angle or bare
            parts = urlsplit(link)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            name = unquote(re.sub(r"\\([()\\])", r"\1", parts.path))
            target = (root / name).resolve()
            if not target.is_relative_to(root) or not target.exists():
                raise ValueError(f"Broken local link in {file.name}: {link}")
            links += 1
    return links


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


def build_paths():
    exe = Path(os.environ.get("AGENTIC_BIN", ROOT / "bin" / "agentic-scaffold")).resolve()
    image = Path(os.environ.get("AGENTIC_WORKER", exe.parent / "worker")).resolve()
    return exe, image


def verify():
    exe, image = build_paths()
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
    links = document_links(ROOT)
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
