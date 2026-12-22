"""Owner review of immutable candidate bytes and bounded diffs for role workers."""

import difflib

from .model import path, require
from .vm import b64


LIMIT = 192 * 1024


def changes(log, record):
    """Match stable file IDs before comparing bytes. An adoption compares with the original import."""
    old = log.snapshot(record["base"])["tree"] if record["base"] is not None else {}
    observation = log.imported() if record["base"] == 0 else None
    if observation:
        old = observation["tree"]
    new = record["tree"]
    before = {entry["id"]: name for name, entry in old.items()}
    after = {entry["id"]: name for name, entry in new.items()}
    budget = LIMIT
    output = []
    for fid in sorted(set(before) | set(after), key=lambda key: (after.get(key, before.get(key)), key)):
        source, target = before.get(fid), after.get(fid)
        a, b = old.get(source, {}), new.get(target, {})
        if a == b and source == target:
            continue
        if not a:
            kind = "added"
        elif not b:
            kind = "removed"
        elif target != source:
            kind = "relocated"
        elif a.get("hash") != b.get("hash"):
            kind = "modified"
        else:
            kind = "metadata"
        row = {
            "file_id": fid,
            "kind": kind,
            "before": source,
            "after": target,
            "old_hash": a.get("hash"),
            "new_hash": b.get("hash"),
        }
        if row["old_hash"] != row["new_hash"]:
            prior = log.content(row["old_hash"]) if row["old_hash"] else b""
            latest = log.content(row["new_hash"]) if row["new_hash"] else b""
            if len(prior) + len(latest) > budget or max(prior.count(b"\n"), latest.count(b"\n")) > 3000:
                row["omitted"] = "Large change. Review the exact file bytes."
            elif b"\0" in prior or b"\0" in latest:
                row["omitted"] = "Binary contents. Review the exact file bytes."
            else:
                try:
                    lines = difflib.unified_diff(
                        prior.decode("utf-8").splitlines(keepends=True),
                        latest.decode("utf-8").splitlines(keepends=True),
                        source or "/dev/null",
                        target or "/dev/null",
                    )
                    row["diff"] = list(lines)
                    budget -= len(prior) + len(latest)
                except UnicodeDecodeError:
                    row["omitted"] = "Non-UTF-8 contents. Review the exact file bytes."
        output.append(row)
    return output


def show(writer, revision, name=None):
    log = writer.log
    record = log.snapshot(revision)
    writer._consistent(record)
    if name is not None:
        file = record["tree"].get(path(name))
        require(file and file["kind"] == "file", "No such file in this revision")
        return {
            "revision": revision,
            "seal": record["seal"],
            "path": name,
            "metadata": file,
            "base64": b64(log.content(file["hash"])),
        }
    return {
        "revision": revision,
        "seal": record["seal"],
        "base": record["base"],
        "task": record["task"],
        "author": record["actor"],
        "generation": record["generation"],
        "operations": record["operations"],
        "changes": changes(log, record),
        "functions": record["functions"],
        "tracking": record["issues"],
        "contracts": log.contracts(record["generation"]),
        "accepted": bool(
            log.db.execute("SELECT 1 FROM decisions WHERE revision=?", (revision,)).fetchone()
        ),
    }
