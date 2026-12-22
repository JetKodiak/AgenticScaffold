"""Persistent owner diagnostics. Initialization never accepts a project or edits its files."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
import errno
import os
from pathlib import Path
import stat
import tempfile
import uuid

from .inventory import compare_observations, scan
from .isolation import Unavailable
from .journal import Journal
from .model import Rejected, digest, fingerprint, require
from .ordinary import ordinary_check


def project_root(start):
    if start is not None:
        root = start.expanduser().resolve(strict=True)
        require(root.is_dir(), "Project must be a directory")
        return root
    cwd = Path.cwd().resolve()
    for folder in (cwd, *cwd.parents):
        if (folder / "scaffold.toml").is_file() or (folder / ".git").exists():
            return folder
    return cwd


def private_root(project, state_home):
    folder = state_home if state_home is not None else Path.home() / ".local/state/agentic-scaffold"
    folder = folder.expanduser().resolve()
    require(not folder.is_relative_to(project), "State storage must be outside the project")
    key = digest(os.fsencode(str(project)))
    target = folder / key
    require(not project.is_relative_to(target), "State storage cannot contain the project")
    return target


def check_private(directory):
    info = directory.lstat()
    require(
        stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
        f"Expected a private, owner-only directory at {directory}",
    )


def initialize_database(project, directory):
    """Publish a complete first observation without replacing a competing one."""
    snapshot = scan(project)
    with tempfile.TemporaryDirectory(dir=directory.parent, prefix="initial-") as temporary:
        pending = Path(temporary) / "observations.sqlite3"
        log = Journal(pending, create=True)
        try:
            with log.transaction():
                log.put("project", uuid.uuid4().hex)
                log.put("root", str(project))
                log.put("observed", snapshot)
                log.put("file_ids", {name: uuid.uuid4().hex for name in snapshot["inventory"]})
                log.put("initial_hash", fingerprint(snapshot))
                log.event("initial inventory", "owner", observed=snapshot["fingerprint"])
        finally:
            log.close()
        try:
            Path(temporary).rename(directory)
        except OSError as exc:
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                raise
            return False
        return True


@contextmanager
def registry(project, state_home, *, initialize=False):
    directory = private_root(project, state_home)
    if initialize:
        directory.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    create = initialize and not directory.exists() and initialize_database(project, directory)
    require(directory.is_dir(), "No inventory. Run agentic-scaffold init first.")
    check_private(directory)
    database = directory / "observations.sqlite3"
    require(database.is_file(), "No inventory. Run agentic-scaffold init first.")
    info = database.lstat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o077, "Observation file is not private")
    log = Journal(database)
    try:
        require(log.get("root") == str(project), "Project location differs from the inventory")
        yield log, create
    finally:
        log.close()


def inspect(command, project, state_home, run_tests=False):
    with registry(project, state_home, initialize=command == "init") as (log, created):
        original = log.get("observed")
        require(
            fingerprint(original) == log.get("initial_hash"), "Damaged inventory. Preserve for review."
        )
        current = original if created else scan(project)
        changes = compare_observations(original, current)
        issues = current["issues"]
        when = datetime.now(UTC).isoformat()
        ordinary = {"status": "not requested"}
        if command == "check" and run_tests:
            try:
                ordinary = ordinary_check(project, current)
            except (Unavailable, Rejected, OSError) as error:
                ordinary = {"status": "unavailable", "reason": str(error)}
        if command in {"check", "resume", "audit"} or ((changes or issues) and not created):
            with log.transaction():
                log.event(
                    command, "owner", observed=current["fingerprint"], changes=changes, issues=issues
                )
                if command == "check":
                    performed = ["inventory reconciliation", "Python static analysis and compilation"]
                    not_run = ["protected acceptance"]
                    if "command" in ordinary:
                        performed.append(ordinary["command"])
                    else:
                        not_run.append("project tests")
                    log.put(
                        "last_check",
                        {
                            "time": when,
                            "fingerprint": current["fingerprint"],
                            "performed": performed,
                            "ordinary": ordinary,
                            "not_run": not_run,
                            "discrepancies": changes,
                            "analysis_issues": issues,
                        },
                    )
                    log.event("diagnostic results", "owner", results=log.get("last_check"))
        last = log.get("last_check")
        pending = [name for name, record in current["inventory"].items() if record["kind"] == "file"]
        contracts = [f"{row['path']}:{row['name']}" for row in current["functions"]]
        next_step = (
            "Preserve and investigate discrepancies before editing."
            if changes or issues
            else "Review file purposes and contracts. Assign a protected writer before managed edits."
        )
        ids = log.get("file_ids")
        report = {
            "mode": "inspection only",
            "mandatory": False,
            "command": command,
            "project_id": log.get("project"),
            "project": str(project),
            "registry": str(log.file),
            "initialized_now": created,
            "configuration": current["configuration"],
            "baseline": original["fingerprint"],
            "observed": current["fingerprint"],
            "accepted": None,
            "proposed": [],
            "active_task": None,
            "next": next_step,
            "files": len(pending),
            "folders": len(current["inventory"]) - len(pending),
            "definitions": len(contracts),
            "unknown_purposes": pending,
            "missing_contracts": contracts,
            "validation": "unverified",
            "last_check": last,
            "discrepancies": changes,
            "analysis_issues": issues,
            "exclusions": current["exclusions"],
            "history_entries": log.db.execute("SELECT count(*) FROM events").fetchone()[0],
        }
        if command in {"init", "resume", "audit"}:
            report.update(
                inventory={
                    name: {**row, "observed_id": ids.get(name)}
                    for name, row in current["inventory"].items()
                },
                functions=current["functions"],
            )
        return report
