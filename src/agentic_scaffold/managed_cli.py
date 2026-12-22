"""Manage private projects through owner-enrolled programs in disposable VMs."""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys

from .enrollment import release
from .isolation import Unavailable
from .managed import assign, backup, create, open_project, restore, resume, run
from .model import Rejected, fingerprint, require
from .reconcile import state
from .review import show
from .vm import Runtime, parse_json, read_owned
from .tracking import validate_fields
from .vm_probe import prove


def parser():
    root = argparse.ArgumentParser(prog="agentic-scaffold managed", description=__doc__)
    sub = root.add_subparsers(dest="command", required=True)
    runtime = Path(sys.argv[0]).resolve().parent / "worker"

    def command(name, usage, *, vault=True, worker=False):
        p = sub.add_parser(name, description=usage, help=usage)
        if vault:
            p.add_argument("vault", type=Path, help="Private project directory outside all checkouts")
        if worker:
            p.add_argument(
                "--runtime", type=Path, default=runtime, help="Owner's installed worker directory"
            )
        p.add_argument("--json", action="store_true", help="Include full owner evidence as JSON")
        return p

    command("doctor", "Boot two workers and test tool access.", vault=False, worker=True)
    for verb in ("create", "init"):
        p = command(verb, "Create a private project with an optional unapproved import.", worker=True)
        p.add_argument("--policy", required=True, type=Path)
        p.add_argument("--source", type=Path)
    p = command("assign", "Issue a new assignment at an exact project state.", worker=True)
    p.add_argument("--previous", required=True, help="Current task identifier")
    p.add_argument("--base", required=True, type=int)
    p.add_argument("--generation", required=True, type=int)
    p.add_argument("--reason", required=True)
    p.add_argument("--policy", required=True, type=Path)
    p = command("run", "Launch one enrolled program. Historical views can only report.", worker=True)
    p.add_argument("worker")
    p.add_argument("--input", type=Path, help="Optional JSON data for this worker")
    p.add_argument("--revision", type=int, help="Show this exact snapshot for a read-only review")
    p = command("code", "Ask one enrolled local model to report or propose a file.", worker=True)
    p.add_argument("worker")
    p.add_argument("--repair", type=int, help="Recover one current proposal with failed checks")
    for verb, help_text in (
        ("check", "Ask the verifier to run every required check."),
        ("accept", "Ask the verifier to accept one checked candidate."),
    ):
        p = command(verb, help_text, worker=True)
        p.add_argument("revision", type=int)
    command("status", "Show the current handoff, open proposals and evidence.")
    p = command("show", "Review a revision or recover its exact file bytes as base64.")
    p.add_argument("revision", type=int)
    p.add_argument("--path", help="One project-relative file name")
    p = command(
        "fingerprints",
        "Compute digests for a reviewed JSON mapping of function contracts.",
        vault=False,
    )
    p.add_argument("file", type=Path)
    command("audit", "Compare the registry, all exports, function records and Git history.")
    command("resume", "Reconcile project history and retry an interrupted export.", worker=True)
    p = command("backup", "Create a separate private database with all referenced bytes.")
    p.add_argument("destination", type=Path)
    p = command("restore", "Restore a verified private backup into a new directory.", worker=True)
    p.add_argument("archive", type=Path)
    p.add_argument("--sha256", required=True, help="Digest recorded when backing up")
    return root


def dispatch(args):
    verb = args.command
    if verb == "fingerprints":
        contracts = parse_json(read_owned(args.file, 2 * 1024 * 1024))
        require(
            isinstance(contracts, dict),
            "Supply a mapping of function identifiers to reviewed specifications",
        )
        for spec in contracts.values():
            validate_fields(spec)
        return {"contracts": {name: fingerprint(spec) for name, spec in contracts.items()}}
    if verb == "doctor":
        runtime = Runtime(args.runtime)
        git = shutil.which("git", path="/usr/bin:/bin")
        require(git, "Git unavailable")
        version = subprocess.check_output([git, "--version"], timeout=10, text=True).strip()
        return {
            "release": release(),
            "runtime": runtime.identity,
            "host": platform.platform(),
            "git": version,
            "checks": {str(uid): prove(runtime, uid) for uid in (1000, 1001)},
            "mode": "Isolated guest programs only. Host checkouts remain inspection-only.",
        }
    if verb in ("create", "init"):
        if verb == "init" and args.vault.exists():
            with open_project(args.vault) as writer, writer.log.transaction():
                return {**state(writer), "created": False}
        return {**create(args.vault, args.policy, args.runtime, args.source), "created": True}
    if verb == "restore":
        return restore(args.archive, args.sha256, args.vault, args.runtime)
    with open_project(args.vault) as writer:
        if verb == "assign":
            return assign(
                writer,
                args.policy,
                args.runtime,
                previous=args.previous,
                base=args.base,
                generation=args.generation,
                reason=args.reason,
            )
        if verb == "run":
            return run(writer, args.runtime, args.worker, revision=args.revision, input_file=args.input)
        if verb == "code":
            return run(writer, args.runtime, args.worker, intent="code", repair=args.repair)
        if verb in ("check", "accept"):
            return run(writer, args.runtime, writer.task.verifier, intent=verb, revision=args.revision)
        if verb == "backup":
            return backup(writer, args.destination)
        if verb == "resume":
            return resume(writer, args.runtime)
        with writer.log.transaction():
            if verb == "show":
                return show(writer, args.revision, args.path)
            return state(writer, full=verb == "audit", audit=verb == "audit")


def display(report):
    if "assignment" not in report:
        print(json.dumps(report, indent=2, ensure_ascii=True))
        return
    task = report["assignment"]
    if report.get("created") is False:
        print("Existing project preserved. The supplied policy and source were ignored.")
    print(f"Project {report['project']} / task {task['task']}")
    print(task["request"])
    print(
        f"Accepted {report['accepted']}, exported {report['exported']}, "
        f"contract generation {report['generation']}"
    )
    print(
        f"Designer {task['designer']}, implementers {', '.join(task['implementers'])}, "
        f"verifier {task['verifier']}"
    )
    print(f"{len(report['inventory'])} accepted paths, {len(report['functions'])} functions")
    source = report["observation"]
    if source:
        print(f"{len(source['tree'])} unapproved import paths, {len(source['functions'])} functions")
    for row in report["proposals"]:
        summary = "stale" if row["stale"] else "open"
        print(f"Proposal {row['revision']} by {row['author']} is {summary}.")
        for item in row["issues"]:
            print(f"  {item}")
        for check in row["checks"]:
            print("  " + ", ".join(f"{name} {value['status']}" for name, value in check.items()))
    for item in report["issues"]:
        print(item)
    print(report["next"])


def main(argv):
    args = parser().parse_args(argv)
    old_mask = os.umask(0o077)
    try:
        report = dispatch(args)
        if args.json:
            print(json.dumps(report, ensure_ascii=True, sort_keys=True))
        else:
            display(report)
        return int(bool(report.get("discrepancies")) or not report.get("ok", True))
    except (
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
        ValueError,
        Rejected,
        Unavailable,
        RuntimeError,
        TypeError,
        KeyError,
        OverflowError,
    ) as exc:
        message = {"command": args.command, "error": str(exc)}
        print(json.dumps(message) if args.json else f"{args.command} failed: {exc}", file=sys.stderr)
        return 2 if isinstance(exc, Unavailable) else 1
    finally:
        os.umask(old_mask)
