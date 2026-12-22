"""Run the same offline project checks in a checkout or a template copy."""

from pathlib import Path
import re
import sys
import unittest

if sys.version_info < (3, 11):
    raise SystemExit("Project checks require Python 3.11 or newer.")

import tomllib


ROOT = Path(__file__).resolve().parents[1]


def layout(root: Path) -> dict[str, Path]:
    config = tomllib.loads((root / "scaffold.toml").read_text(encoding="utf-8"))
    if type(config["format"]) is not int or config["format"] != 1 or config["language"] != "python":
        raise ValueError("Expected format 1 and the Python profile in scaffold.toml")
    for field in ("origin_version", "template_version", "manager_version"):
        if not re.fullmatch(r"\d+\.\d+\.\d+", config[field]):
            raise ValueError(f"Invalid {field} in scaffold.toml")
    if config["python_minimum"] != "3.11":
        raise ValueError("Review the check command and CI matrix before changing python_minimum")
    if config["conventions"]["test_pattern"] != "test_*.py":
        raise ValueError("Unrecognized test discovery pattern")
    paths = {}
    for name in ("source", "tests", "tasks", "decisions"):
        local = Path(config["paths"][name])
        path = (root / local).resolve()
        if local.is_absolute() or not path.is_relative_to(root) or path == root or not path.is_dir():
            raise ValueError(f"Invalid {name} directory in scaffold.toml")
        paths[name] = path
    if len(set(paths.values())) != len(paths):
        raise ValueError("Each configured directory must have a distinct path")
    return paths


def check_docs(root: Path) -> None:
    """Check local inline file links in the starter's Markdown documents."""
    docs = [
        root / "README.md",
        root / "AGENTS.md",
        root / "docs/requirements.md",
        root / "docs/architecture.md",
        *(root / "docs").rglob("*.md"),
    ]
    for doc in sorted(set(docs)):
        text = doc.read_text(encoding="utf-8")
        if re.search(r"^(?:<<<<<<< |=======\s*$|>>>>>>> )", text, re.MULTILINE):
            raise ValueError(f"Unresolved merge conflict in {doc.relative_to(root)}")
        for target in re.findall(r"\]\(([^\s)]+)\)", text):
            name = target.split("#", 1)[0]
            if not name or re.match(r"[a-zA-Z]+:", name):
                continue
            path = (doc.parent / name).resolve()
            if not path.is_relative_to(root) or not path.exists():
                raise ValueError(f"Broken local link in {doc.relative_to(root)}: {target}")


def main() -> int:
    paths = layout(ROOT)
    check_docs(ROOT)
    for directory in (paths["source"], paths["tests"]):
        for file in directory.rglob("*.py"):
            compile(file.read_bytes(), str(file), "exec")
    sys.path.insert(0, str(paths["source"]))
    suite = unittest.defaultTestLoader.discover(str(paths["tests"]))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped or result.expectedFailures:
        print("Incomplete test run. Check discovery, skips and expected failures.", file=sys.stderr)
        return 1
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, SyntaxError, TypeError, ValueError) as error:
        raise SystemExit(f"Project check failed: {error}") from error
