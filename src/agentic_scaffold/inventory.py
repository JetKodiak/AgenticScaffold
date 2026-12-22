"""Read-only discovery and comparison. Never load, follow or run project modules."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat
import tomllib

from . import __version__
from .model import Rejected, alias, fingerprint, path
from .tracking import observe, relationships


# Ignored *by this diagnostic* regardless of the project's own .gitignore.
# Report each exclusion so an incomplete inventory is never labeled complete.
SKIP = {".venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
MAX_CODE = 2_000_000


def file_details(parent, leaf, name, expected):
    fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not os.path.samestat(info, expected):
            raise Rejected("Unsafe file or changed identity")
        collect = name.lower().endswith(".py") or name == "scaffold.toml"
        checksum = hashlib.sha256()
        data = bytearray()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
            if collect and len(data) <= MAX_CODE:
                data.extend(block[: MAX_CODE + 1 - len(data)])
        final = os.fstat(fd)
        if (info.st_mtime_ns, info.st_size, info.st_ctime_ns) != (
            final.st_mtime_ns,
            final.st_size,
            final.st_ctime_ns,
        ):
            raise Rejected("File changed while reading")
    return {"kind": "file", "hash": checksum.hexdigest(), "bytes": info.st_size}, bytes(data)


def configuration(data):
    if len(data) > MAX_CODE:
        return {}, ["Configuration exceeds inspection limit"]
    try:
        raw = tomllib.loads(data.decode("utf-8"))
        fields = ("format", "language", "origin_version", "template_version", "manager_version")
        config = {key: raw[key] for key in fields}
        if type(config["format"]) is not int or not all(isinstance(config[k], str) for k in fields[1:]):
            return {}, ["Invalid configuration fields"]
    except (UnicodeError, ValueError, KeyError, RecursionError):
        return {}, ["Unreadable or incomplete scaffold.toml"]
    issues = []
    if config["format"] != 1 or config["language"] != "python":
        issues.append("Unsupported configuration format or language")
    if config["manager_version"] not in {"0.1.0", "0.2.0", "0.2.1", __version__}:
        issues.append(
            f"Project specifies manager {config['manager_version']}. Installed {__version__}."
        )
    return config, issues


def scan(root: Path, *, analyze=True) -> dict:
    """Walk from directory handles, refusing links and non-regular entries."""
    inventory, functions, issues, excluded = {}, [], [], []
    config = {}
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def walk(folder, directory):
        nonlocal config
        names = set()
        for leaf in sorted(os.listdir(folder)):
            name = f"{directory}/{leaf}" if directory else leaf
            canonical = alias(leaf)
            if canonical in names:
                issues.append(f"{name}: ambiguous spelling")
            names.add(canonical)
            if (not directory and canonical == ".git") or canonical in SKIP:
                excluded.append(name)
                continue
            if (
                canonical == ".env"
                or (canonical.startswith(".env.") and canonical != ".env.example")
                or canonical.endswith((".pem", ".p12", ".key", ".local.toml"))
            ):
                excluded.append(name)
                issues.append(f"{name}: excluded private file")
                continue
            try:
                path(name)
                info = os.stat(leaf, dir_fd=folder, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    if directory.count("/") > 80:
                        raise Rejected("Folder depth limit")
                    child = os.open(leaf, flags, dir_fd=folder)
                    try:
                        if not os.path.samestat(os.fstat(child), info):
                            raise Rejected("Folder changed while scanning")
                        inventory[name] = {"kind": "directory"}
                        walk(child, name)
                    finally:
                        os.close(child)
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    inventory[name], data = file_details(folder, leaf, name, info)
                    if name == "scaffold.toml":
                        config, findings = configuration(data)
                    elif analyze:
                        found, findings = observe(name, data)
                        functions.extend(found)
                    else:
                        findings = []
                    issues.extend(f"{name}: {message}" for message in findings)
                else:
                    raise Rejected("Link or non-regular file refused")
            except (OSError, UnicodeError, Rejected) as error:
                issues.append(f"{name}: {error}")

    descriptor = os.open(root, flags)
    try:
        walk(descriptor, "")
    finally:
        os.close(descriptor)
    if "scaffold.toml" not in inventory:
        issues.append("Missing scaffold.toml. Using the Python inspection profile only.")
    relationships(functions)
    return {
        "inventory": inventory,
        "functions": functions,
        "issues": issues,
        "exclusions": excluded,
        "configuration": config,
        "fingerprint": fingerprint(inventory),
    }


def compare_observations(original, live):
    changes = []
    old, new = original["inventory"], live["inventory"]
    for name in sorted(set(old) | set(new)):
        if name not in old:
            changes.append(f"Unregistered {new[name]['kind']}: {name}")
        elif name not in new:
            changes.append(f"Missing {old[name]['kind']}: {name}")
        elif new[name] != old[name]:
            changes.append(f"Modified: {name}")

    def definitions(records):
        return {(item["path"], item["name"]): item for item in records}

    prior = definitions(original["functions"])
    observed = definitions(live["functions"])
    for key in sorted(set(prior) | set(observed)):
        label = ":".join(key)
        if key not in prior:
            changes.append(f"Unregistered function: {label}")
        elif key not in observed:
            changes.append(f"Missing function: {label}")
        else:
            changes.extend(
                f"Changed {field}: {label}"
                for field in ("signature", "line", "end", "implementation")
                if prior[key][field] != observed[key][field]
            )
    return changes
