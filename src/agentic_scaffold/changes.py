"""Apply a batch to an in-memory inventory inside a proposal transaction."""

import base64
import binascii
import uuid
from pathlib import PurePosixPath

from .model import Rejected, alias, exact, parent, path, require, text


def _bytes(value):
    require(isinstance(value, str) and len(value) <= 32 * 1024 * 1024, "Expected bounded base64")
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise Rejected("Invalid base64") from exc


def _empty_slot(tree, name):
    folder = parent(name)
    require(
        folder == "." or tree.get(folder, {}).get("kind") == "directory", f"Missing folder: {folder}"
    )
    require(all(alias(name) != alias(used) for used in tree), f"Path already occupied: {name}")


def _previous_version(journal, change):
    version = change["from_revision"]
    require(type(version) is int and 0 <= version < 2**63, "Invalid restore revision")
    require(
        journal.db.execute("SELECT 1 FROM decisions WHERE revision=?", (version,)).fetchone(),
        "Can only restore an accepted version",
    )
    old = journal.snapshot(version)["tree"]
    entry = old.get(change["from_path"])
    require(entry and entry["kind"] == "file", "No such historical file")
    journal.content(entry["hash"])
    return entry


def apply_batch(journal, assignment, actor, current, version, changes):
    require(isinstance(changes, list) and 1 <= len(changes) <= 100, "Expected 1 to 100 changes")
    tree = current["tree"].copy()
    history = []
    for change in changes:
        require(isinstance(change, dict), "Expected an operation")
        op = text(change.get("operation"), "operation")
        require(op in assignment.operations, "Operation outside assignment")
        name = path(change.get("path"))
        require(name in assignment.editable, f"Outside scope: {name}")
        purpose = text(change.get("purpose"), "purpose")
        fields = "operation path purpose"
        result = {"actor": actor, "task": assignment.task, "version": version}
        record = {k: v for k, v in change.items() if k != "content"}
        if op in ("create", "mkdir"):
            exact(change, fields + " examined reason" + (" content" if op == "create" else ""))
            _empty_slot(tree, name)
            # The worker has to identify the exact inventory it examined. This
            # records a reason for reuse decisions, not proof of human judgment.
            require(change["examined"] == sorted(current["tree"]), "Review the current inventory first")
            text(change["reason"], "reason for creating instead of reusing")
            entry = {
                "id": uuid.uuid4().hex,
                "purpose": purpose,
                "kind": "file" if op == "create" else "directory",
            }
            if op == "create":
                entry["hash"] = journal.store(_bytes(change["content"]))
            tree[name] = {**entry, **result}
        elif op == "restore":
            exact(change, fields + " from_revision from_path")
            require(path(change["from_path"]) in assignment.editable, "Historical path outside scope")
            require(
                name.lower().endswith(".py") == change["from_path"].lower().endswith(".py"),
                "Cannot change code tracking by restoring a file",
            )
            entry = _previous_version(journal, change)
            locations = [k for k, v in tree.items() if v["id"] == entry["id"]]
            if locations:
                require(locations == [name], "Move the active file explicitly before restoring")
            else:
                _empty_slot(tree, name)
            tree[name] = {**entry, **result}
        else:
            entry = tree.get(name)
            require(entry and entry["kind"] == "file", f"Missing file: {name}")
            if op == "edit":
                exact(change, fields + " content")
                checksum = journal.store(_bytes(change["content"]))
                require(checksum != entry["hash"], "No content change")
                tree[name] = {**entry, **result, "hash": checksum}
            elif op in ("move", "rename"):
                exact(change, fields + " destination")
                destination = path(change["destination"])
                require(destination in assignment.editable, "Destination outside scope")
                _empty_slot(tree, destination)
                if op == "rename":
                    require(parent(name) == parent(destination), "Rename must keep the parent")
                else:
                    require(
                        PurePosixPath(name).name == PurePosixPath(destination).name,
                        "Move must keep the filename",
                    )
                require(
                    name.lower().endswith(".py") == destination.lower().endswith(".py"),
                    "Cannot change code tracking by renaming a file",
                )
                tree[destination] = {**tree.pop(name), **result}
            else:
                exact(change, fields)
                require(op in ("archive", "delete"), "Unknown operation")
                del tree[name]
        record["file_id"] = entry["id"]
        history.append(record)
    return tree, history
