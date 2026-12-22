"""Owner inputs for a managed project. No code from the input directory runs here."""

from importlib import resources
from pathlib import Path
import platform
import uuid

from . import __version__
from .inventory import scan
from .local_model import validate_binding
from .model import Task, alias, digest, exact, fingerprint, path, require, text
from .ordinary import _read_file
from .tracking import inspect_tree
from .verification import validate_cases
from .vm import parse_json, read_owned


MAX_TREE = 32 * 1024 * 1024
MAX_FILES = 2048
MAX_PROGRAM = 512 * 1024
PRIVATE = {
    ".aws",
    ".ssh",
    ".gnupg",
    ".codex",
    ".agents",
    ".manager",
    "private.sqlite3",
    "collaboration.git",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "id_rsa",
    "id_ed25519",
    ".git-credentials",
}


def release():
    package = resources.files("agentic_scaffold")
    modules = {
        p.name: digest(p.read_bytes())
        for p in package.iterdir()
        if p.name.endswith(".py") and p.is_file()
    }
    require("verification.py" in modules and "vm.py" in modules, "Incomplete manager installation")
    return {"version": __version__, "python": platform.python_version(), "code": fingerprint(modules)}


def external_location(value):
    """Require an existing parent and refuse to create state within another project."""
    value = Path(value).expanduser().absolute()
    require(value.name not in {"", ".", ".."} and not value.is_symlink(), "Unsafe location")
    result = value.parent.resolve(strict=True) / value.name
    for ancestor in result.parents:
        require(
            alias(ancestor.name) not in {".git", ".manager", "collaboration.git"}
            and not any(
                (ancestor / marker).exists() for marker in ("scaffold.toml", ".git", "private.sqlite3")
            ),
            "Keep private state outside projects and Git directories",
        )
    return result


def disjoint(a, b):
    a, b = a.resolve(), b.resolve()
    require(
        not a.is_relative_to(b) and not b.is_relative_to(a), f"Use separate locations for {a} and {b}"
    )


def source_root(value):
    root = Path(value).expanduser().absolute()
    require(root.is_dir() and not root.is_symlink(), "Expected a plain source directory")
    root = root.resolve(strict=True)
    for ancestor in (root, *root.parents):
        require(
            not (ancestor / "private.sqlite3").exists()
            and alias(ancestor.name) not in {".git", ".manager", "collaboration.git"},
            "Do not import manager, history or Git data",
        )
    return root


def observe_source(root):
    manifest = scan(root, analyze=False)
    problems = [
        issue
        for issue in manifest["issues"]
        if issue != "Missing scaffold.toml. Using the Python inspection profile only."
    ]
    require(not problems, "Unsafe or incompatible import: " + ", ".join(problems[:8]))
    entries = manifest["inventory"]
    require(0 < len(entries) <= MAX_FILES, "Expected 1 to 2048 import paths")
    require(sum(item.get("bytes", 0) for item in entries.values()) <= MAX_TREE, "Import exceeds 32 MiB")
    tree, contents = {}, {}
    for name, entry in entries.items():
        require(
            not set(alias(name).split("/")) & PRIVATE
            and not alias(name).endswith(
                (".sqlite3", ".sqlite3-journal", ".sqlite3-shm", ".sqlite3-wal", ".pfx")
            ),
            f"Remove private state from the import copy: {name}",
        )
        if entry["kind"] == "file":
            contents[entry["hash"]] = _read_file(root, name, entry)
        item = {k: v for k, v in entry.items() if k != "bytes"}
        tree[name] = {
            **item,
            "id": uuid.uuid4().hex,
            "actor": "import",
            "purpose": None,
            "task": None,
            "version": 0,
        }
    require(scan(root, analyze=False) == manifest, "Source changed during import")
    functions, issues = inspect_tree(tree, contents.__getitem__, {})
    return (
        {
            "source": str(root),
            "tree": tree,
            "configuration": manifest["configuration"],
            "fingerprint": manifest["fingerprint"],
            "exclusions": manifest["exclusions"],
            "functions": functions,
            "issues": issues,
            "validation": "unverified",
        },
        contents,
    )


def prior_workers(journal):
    workers = {}
    if journal:
        for row in journal.db.execute("SELECT task FROM assignments ORDER BY rowid"):
            _, previous = journal.assignment(row[0])
            for name, worker in previous["workers"].items():
                require(workers.setdefault(name, worker) == worker, "Worker history differs")
    return workers


def prepare(policy_file, runtime, vault, *, journal=None, source=None, observation=None):
    """Snapshot the enrolled programs. Never read them from a live project at launch."""
    file = Path(policy_file).expanduser().absolute()
    disjoint(file, vault)
    if source:
        disjoint(file, source)
    config = parse_json(read_owned(file, 2 * 1024 * 1024))
    exact(config, "task request workers editable designable operations contracts cases")
    workers = config["workers"]
    require(isinstance(workers, dict) and 3 <= len(workers) <= 32, "Expected 3 to 32 workers")
    names = {"designer": [], "implementer": [], "verifier": []}
    previous = prior_workers(journal)
    known_names = {alias(k): k for k in previous}
    known_code = {v["digest"]: k for k, v in previous.items()}
    uid = max([v["uid"] for v in previous.values()] + [999])
    bindings, objects = {}, {}
    for name, worker in sorted(workers.items()):
        text(name, "worker")
        has_agent = isinstance(worker, dict) and "agent" in worker
        exact(worker, "program role agent" if has_agent else "program role")
        role = text(worker["role"], "role")
        require(role in names, "Unknown worker role")
        if has_agent:
            validate_binding(worker["agent"], role, config["editable"], config["operations"])
        names[role].append(name)
        program = file.parent / path(worker["program"])
        disjoint(program, vault)
        if source:
            disjoint(program, source)
        require(program.resolve().is_relative_to(file.parent.resolve()), "Worker escapes policy folder")
        data = read_owned(program, MAX_PROGRAM)
        require(data.decode("utf-8").strip(), "Empty worker")
        key = digest(data)
        require(known_names.setdefault(alias(name), name) == name, "Worker spelling changed")
        require(
            known_code.setdefault(key, name) == name, "Worker program already bound to another identity"
        )
        if name in previous:
            binding = previous[name]
            require(
                (binding["role"], binding["digest"]) == (role, key),
                "An enrolled worker cannot change role or code",
            )
            require(binding.get("agent") == worker.get("agent"), "Enrolled model binding changed")
        else:
            uid += 1
            require(uid < 60000, "Worker identity limit reached")
            binding = {"role": role, "digest": key, "uid": uid}
            if has_agent:
                binding["agent"] = worker["agent"]
        objects[key] = data
        bindings[name] = binding
    require(
        len(names["designer"]) == len(names["verifier"]) == 1 and names["implementer"],
        "Assign one designer, one verifier and at least one implementer",
    )
    contracts, cases = config["contracts"], config["cases"]
    validate_cases(contracts, cases)
    source_fingerprint = fingerprint(observation) if observation else None
    if journal:
        source_fingerprint = journal.assignment(journal.get("task"))[1]["source"]
    policy = {
        "format": 1,
        "release": release(),
        "runtime": runtime.identity,
        "workers": bindings,
        "contracts": contracts,
        "cases": cases,
        "source": source_fingerprint,
    }
    task = Task.from_mapping(
        {
            "task": config["task"],
            "request": config["request"],
            "designer": names["designer"][0],
            "verifier": names["verifier"][0],
            "implementers": names["implementer"],
            "editable": config["editable"],
            "designable": config["designable"],
            "operations": config["operations"],
            "checks": ["contract coverage", *sorted(cases)],
            "authority": fingerprint(policy),
        }
    )
    return task, policy, objects
