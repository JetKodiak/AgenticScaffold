"""The owner launches a fresh worker for exactly one request."""

import hashlib
import os
from pathlib import Path
import stat
import uuid

from . import coding, local_model
from .enrollment import disjoint, external_location, observe_source, prepare, release, source_root
from .journal import Journal
from .model import fingerprint, require, text
from .reconcile import export_issues, registry, state
from .review import changes
from .service import Writer, passed
from .tracking import inspect_tree
from .verification import Verifier, files_for
from .vm import Runtime, parse_json, read_owned, verify_private
from .vm_probe import prove


def vault_path(value):
    root = external_location(value)
    verify_private(root)
    private = root / "private.sqlite3"
    info = private.lstat()
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.getuid()
        and not info.st_mode & 0o077
        and info.st_nlink == 1,
        "Unsafe registry permissions",
    )
    for name in ("exports", "collaboration.git"):
        folder = root / name
        require(folder.is_dir() and not folder.is_symlink(), f"Missing or unsafe {name}")
    return root


def open_project(value):
    return Writer(vault_path(value), None)


def require_clean(writer):
    registry(writer)
    issues = export_issues(writer)
    require(not issues, "Resolve discrepancies before running a worker: " + ", ".join(issues[:8]))


def create(vault, policy, directory, source=None):
    vault = external_location(vault)
    require(not vault.exists(), "Destination exists. Use status or choose a new location.")
    root = source_root(source) if source else None
    observation, contents = None, {}
    if root:
        disjoint(vault, root)
        disjoint(root, directory)
        disjoint(root, Path(__file__).resolve().parent)
        observation, contents = observe_source(root)
    disjoint(vault, directory)
    runtime = Runtime(directory)
    task, protected, programs = prepare(policy, runtime, vault, source=root, observation=observation)
    require(not set(contents) & set(programs), "A worker program is also present in the project")
    prove(runtime)
    with (
        Writer(
            vault,
            Verifier(runtime),
            create=task,
            policy=protected,
            objects={**contents, **programs},
            observation=observation,
        ) as writer,
        writer.log.transaction(),
    ):
        return state(writer, full=True)


def assign(writer, policy, directory, *, previous, base, generation, reason):
    with writer.log.transaction():
        require_clean(writer)
        observation = writer.log.imported()
        root = Path(observation["source"]) if observation else None
        runtime = Runtime(directory)
        disjoint(writer.base, runtime.root)
        if root:
            disjoint(root, runtime.root)
        task, protected, programs = prepare(
            policy, runtime, writer.base, journal=writer.log, source=root
        )
        current = writer.log.snapshot(base)
        require(
            not set(programs) & {item.get("hash") for item in current["tree"].values()},
            "A worker program is also present in the project",
        )
    prove(runtime)
    writer.assign(
        task, protected, programs, previous=previous, base=base, generation=generation, reason=reason
    )
    with writer.log.transaction():
        return state(writer)


def summaries(checks):
    return [
        {
            key: {
                "status": row["status"],
                "failed_steps": [
                    name
                    for name, step in row.get("steps", {}).items()
                    if step.get("status") != "passed"
                ],
            }
            for key, row in check.items()
        }
        for check in checks
    ]


def handoff(writer, principal, intent, revision, extra):
    report = state(writer)
    require(not report["discrepancies"], "Resolve project discrepancies before assigning work")
    base = report["accepted"]
    role = writer.task.role(principal)
    observation = report["observation"]
    selected = revision if revision is not None else base
    if revision is not None:
        record = writer.log.snapshot(revision)
        writer._consistent(record)
        tree = record["tree"]
        if intent in ("check", "accept"):
            require(role == "verifier", "Verifier required")
            require(
                record["base"] == base
                and record["generation"] == report["generation"]
                and record["task"] == writer.task.task,
                "Cannot verify a stale candidate",
            )
    else:
        tree = observation["tree"] if observation else report["inventory"]
    functions, issues = inspect_tree(tree, writer.log.content, report["contracts"])
    proposals = []
    for item in report["proposals"]:
        proposals.append(
            {
                k: item[k]
                for k in (
                    "revision",
                    "base",
                    "task",
                    "author",
                    "generation",
                    "issues",
                    "operations",
                    "stale",
                )
            }
        )
        proposals[-1]["checks"] = summaries(item["checks"])
        proposals[-1]["unfinished_checks"] = len(item["unfinished_checks"])
    events = [
        event
        for event in report["history"]
        if event["kind"] in {"report", "amendment requested", "submitted", "accepted", "checked"}
    ]
    package = {
        "format": 1,
        "worker": principal,
        "role": role,
        "project": report["project"],
        "task": writer.task.task,
        "request": writer.task.request,
        "base": base,
        "generation": report["generation"],
        "intent": intent,
        "view_revision": selected,
        "unreviewed_import": bool(observation and revision is None),
        "editable": list(writer.task.editable),
        "designable": list(writer.task.designable),
        "operations": list(writer.task.operations),
        "required": list(writer.task.checks),
        "inventory": tree,
        "functions": functions,
        "contracts": report["contracts"],
        "changes": changes(writer.log, record) if revision is not None else [],
        "tracking": issues,
        "findings": report["issues"],
        "checks_current": report["checks_current"],
        "accepted_checks": summaries(report["accepted_checks"]),
        "proposals": proposals,
        "history": events,
        "next": report["next"],
        "input": extra,
    }
    return package, files_for(writer.log, tree)


def bind(package, message):
    require(isinstance(message, dict), "Expected one worker request")
    require(
        not (
            set(message)
            & {
                "task",
                "role",
                "actor",
                "identity",
                "principal",
                "worker",
                "base",
                "generation",
                "session",
                "results",
                "authority",
            }
        ),
        "Only the owner can bind identity, role, task, revision and evidence",
    )
    action = text(message.get("action"), "action")
    if package["intent"] in ("check", "accept"):
        require(
            action == package["intent"] and message.get("revision") == package["view_revision"],
            "Verifier must address the exact assigned revision and decision",
        )
    elif package["intent"] == "review":
        require(
            action == "report",
            "Historical view is read-only. Report findings on the selected revision.",
        )
    else:
        require(action not in ("check", "accept"), "Use the owner's explicit check or accept command")
    return {**message, **{key: package[key] for key in ("base", "task", "generation")}}


def run(writer, directory, principal, *, intent="run", revision=None, input_file=None, repair=None):
    require(intent == "code" or repair is None, "Only code sessions can request a repair")
    require(intent != "code" or (input_file is None and revision is None),
            "Coding sessions use only the owner's handoff")
    extra = None
    if input_file:
        disjoint(writer.base, input_file)
        extra = parse_json(read_owned(input_file, 1024 * 1024))
    if intent == "run" and revision is not None:
        intent = "review"
    require(intent in ("run", "check", "accept", "review", "code"), "Unknown session purpose")
    require(intent in ("run", "code") or revision is not None, "Assign a revision")
    with writer.log.transaction():
        writer._active()
        writer.task.role(principal)
        require(writer.policy["release"] == release(), "Installed manager or Python changed")
        runtime = Runtime(directory, expected=writer.policy["runtime"])
        worker = writer.policy["workers"][principal]
        program = writer.log.content(worker["digest"]).decode("utf-8")
        agent = worker.get("agent")
        require((intent == "code") == (agent is not None),
                "Use managed code only for an enrolled coding agent")
        if agent:
            package, job = coding.handoff(writer, principal, agent, repair)
        else:
            package, files = handoff(writer, principal, intent, revision, extra)
        session = uuid.uuid4().hex
        writer.log.event(
            "session launched",
            principal,
            package["base"],
            session=session,
            task=package["task"],
            generation=package["generation"],
            intent=intent,
            view=package["view_revision"],
            program=worker["digest"],
            runtime=runtime.identity,
            payload=fingerprint([package, job] if agent else package),
        )
    # No database lock while the role worker runs. The writer compares the task,
    # base revision and generation again under its lock on receiving the reply.
    try:
        if agent:
            reply, receipt = local_model.generate(agent, job)
            writer.log.event("model response", principal, package["base"], session=session, **receipt)
            with writer.log.transaction():
                writer._active()
                writer._current(package)
            adapter = {"inventory": package["inventory"], "input": reply}
            message = runtime.message(program, adapter, uid=worker["uid"], files={})
            coding.confirm(message, reply, package["inventory"])
        else:
            message = runtime.message(program, package, uid=worker["uid"], files=files)
        request = bind(package, message)
        runtime.validate()
        require(writer.policy["release"] == release(), "Manager changed during the session")
        writer.verify = Verifier(runtime)
        result = writer.request(principal, request, session=session)
    except Exception as exc:
        writer.log.event(
            "session failed",
            principal,
            package["base"],
            session=session,
            reason=str(exc)[:800],
            accepted=writer.log.get("accepted"),
            exported=writer.log.get("exported"),
        )
        raise
    action = request["action"]
    return {
        "project": package["project"],
        "task": package["task"],
        "worker": principal,
        "role": package["role"],
        "session": session,
        "action": action,
        "purpose": request["purpose"],
        "result": result,
        "accepted": writer.log.get("accepted"),
        "exported": writer.log.get("exported"),
        "generation": writer.log.get("generation"),
        "ok": action != "check" or passed(result, writer.task.checks),
    }


def resume(writer, directory):
    with writer.log.transaction():
        registry(writer, full=True)
        pending = writer.log.get("accepted") != writer.log.get("exported") or any(
            writer.publication.work.glob("pending-*")
        )
    if pending:
        require(writer.policy["release"] == release(), "Use the recorded manager for export recovery")
        prove(Runtime(directory, expected=writer.policy["runtime"]))
        writer.publish()
    with writer.log.transaction():
        return state(writer, full=True, audit=True)


def archive_hash(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backup(writer, destination):
    destination = external_location(destination)
    disjoint(destination, writer.base)
    observed = writer.log.imported()
    if observed:
        disjoint(destination, Path(observed["source"]))
    with writer.log.transaction():
        registry(writer, full=True)
    writer.log.backup(destination)
    return {
        "file": str(destination),
        "sha256": archive_hash(destination),
        "bytes": destination.stat().st_size,
        "project": writer.log.get("project"),
    }


def restore(archive, expected, vault, directory):
    archive = external_location(archive)
    info = archive.lstat()
    require(
        info.st_uid == os.getuid()
        and stat.S_ISREG(info.st_mode)
        and not info.st_mode & 0o077
        and info.st_nlink == 1,
        "Unsafe backup",
    )
    require(archive_hash(archive) == expected, "Backup digest differs")
    vault = external_location(vault)
    require(not vault.exists(), "Restore only into a new directory")
    disjoint(vault, archive)
    disjoint(vault, directory)
    log = Journal(archive)
    try:
        _, policy = log.assignment(log.get("task"))
        observed = log.imported()
        if observed:
            disjoint(vault, Path(observed["source"]))
        require(
            policy["release"] == release(), "Use the same release and Python to restore this backup"
        )
        runtime = Runtime(directory, expected=policy["runtime"])
    finally:
        log.close()
    prove(runtime)
    require(archive_hash(archive) == expected, "Backup changed during review")
    Writer.restore_copy(archive, vault, Verifier(runtime))
    with open_project(vault) as restored, restored.log.transaction():
        result = state(restored, full=True, audit=True)
        require(not result["discrepancies"], "Restored project has unresolved discrepancies")
        return result
