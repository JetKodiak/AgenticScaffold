"""Run the same offline project checks in a checkout or a template copy."""

from pathlib import Path
import re
import sys
import unittest
from urllib.parse import unquote, urlsplit

if sys.version_info < (3, 11):
    raise SystemExit("Project checks require Python 3.11 or newer.")

import tomllib


ROOT = Path(__file__).resolve().parents[1]
INLINE_LINK = re.compile(
    r"""\]\(\s*(?:<([^<>\r\n]+)>|((?:\\[^\n]|[^\s()<>\\]|\([^()\n]*\))+))"""
    r"""(?:\s+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\([^()]*\)))?\s*\)"""
)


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
        if name == "tests":
            if local.is_absolute() or ".." in local.parts:
                raise ValueError("The tests directory must use a project-relative path")
            for component in (local, *local.parents):
                if (root / component).is_symlink():
                    raise ValueError(f"Test directory uses a symbolic link: {component}")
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
        for angle, bare in INLINE_LINK.findall(text):
            target = angle or bare
            parts = urlsplit(target)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            name = unquote(re.sub(r"\\([()\\])", r"\1", parts.path))
            path = (doc.parent / name).resolve()
            if not path.is_relative_to(root) or not path.exists():
                raise ValueError(f"Broken local link in {doc.relative_to(root)}: {target}")


def discover_tests(directory: Path) -> unittest.TestSuite:
    """Require a discovered unittest case defined in every test_*.py file."""
    missing = set()
    folders = [directory]
    while folders:
        for item in folders.pop().iterdir():
            if item.is_symlink() and (item.is_dir() or item.match("test_*.py")):
                raise ValueError(f"Cannot verify tests through a symbolic link: {item}")
            if item.is_dir():
                folders.append(item)
            elif item.match("test_*.py"):
                missing.add(item)

    loader = unittest.TestLoader()
    suite = loader.discover(str(directory), pattern="test_*.py")
    if loader.errors:
        raise ValueError("Test discovery failed.\n" + "\n".join(loader.errors))
    pending = [suite]
    while pending:
        case = pending.pop()
        if isinstance(case, unittest.TestSuite):
            pending.extend(case)
        else:
            module = sys.modules.get(type(case).__module__)
            if module and hasattr(module, "__file__") and module.__file__:
                missing.discard(Path(module.__file__).resolve())
    if missing:
        names = ", ".join(sorted(p.relative_to(directory).as_posix() for p in missing))
        raise ValueError(
            f"Incomplete test run. No tests discovered in {names}. "
            "Use valid Python module names, put __init__.py in each nested test directory "
            "and define a unittest.TestCase with a test method in each test file."
        )
    return suite


def main() -> int:
    paths = layout(ROOT)
    check_docs(ROOT)
    for directory in (paths["source"], paths["tests"]):
        for file in directory.rglob("*.py"):
            compile(file.read_bytes(), str(file), "exec")
    sys.path.insert(0, str(paths["source"]))
    suite = discover_tests(paths["tests"])
    expected = suite.countTestCases()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not expected or result.testsRun != expected or result.skipped or result.expectedFailures:
        print("Incomplete test run. Check discovery, skips and expected failures.", file=sys.stderr)
        return 1
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, SyntaxError, TypeError, ValueError) as error:
        raise SystemExit(f"Project check failed: {error}") from error
