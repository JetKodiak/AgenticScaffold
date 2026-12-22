"""Build a self-contained agentic-scaffold executable with the current Python."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipapp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Dedicated destination outside managed checkouts")
    args = parser.parse_args()
    if sys.version_info < (3, 11) or os.name != "posix":
        parser.error("Use Python 3.11 or newer on a POSIX system.")
    python = Path(sys.executable).resolve()
    if any(c.isspace() for c in str(python)):
        parser.error("The Python executable path must not contain spaces.")
    target = args.directory.expanduser().resolve()
    if any((parent / "scaffold.toml").exists() for parent in [target, *target.parents]):
        parser.error("Choose a destination outside the project.")
    source = Path(__file__).resolve().parent / "src"
    if target.is_relative_to(source):
        parser.error("Choose a destination outside the package source.")
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    output = target / "agentic-scaffold"
    if output.exists() or output.is_symlink():
        parser.error(f"Existing file preserved. Choose a new directory: {output}")
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        candidate = Path(tmp) / "agentic-scaffold"
        zipapp.create_archive(
            source,
            candidate,
            interpreter=f"{python} -I",
            filter=lambda name: name.suffix == ".py" and "__pycache__" not in name.parts,
        )
        candidate.chmod(0o700)
        subprocess.run([candidate, "--version"], check=True, timeout=10)
        os.link(candidate, output)
    print(output)


if __name__ == "__main__":
    main()
