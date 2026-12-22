"""Inspect host checkouts or use managed commands for isolated projects."""

import argparse
import json
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys

from . import __version__
from .access import probe
from .exercise import exercise
from .inspection import inspect, project_root
from .isolation import Unavailable
from .model import Rejected
from .proof import access_proof


COMMANDS = {
    "init": "Inventory a project once without changing the checkout or approving existing code.",
    "doctor": "Report runtime support and test a disposable macOS worker.",
    "status": "Show open findings, the baseline, and the latest diagnostic check.",
    "check": "Record static diagnostics. Protected acceptance remains unavailable on host projects.",
    "audit": "Compare the current files and functions with the original inventory.",
    "resume": "Reconcile files and return a fresh read-only handoff.",
    "proof": "Exercise the trusted writer and competing sandboxed clients on synthetic files.",
    "exercise": "Run the isolated Python preference assignment and restore its backup.",
}


def doctor():
    report = {
        "mode": "inspection only",
        "mandatory": False,
        "python": platform.python_version(),
        "platform": sys.platform,
        "sqlite": sqlite3.sqlite_version,
        "git": shutil.which("git", path="/usr/bin:/bin"),
        "profile": "Python definitions, methods and nested functions. Dynamic calls need review.",
        "host_controls": "No external identity provider, restricted host launcher or independent host verifier.",
    }
    try:
        report["prevention"] = probe()
    except (OSError, Unavailable) as error:
        report["probe_error"] = str(error)
    report["next"] = (
        "Use inspection commands here. Run managed doctor to test the separate VM installation."
    )
    return report


def display(data):
    if "project_id" in data:
        print(f"{data['project']}  [{data['mode']}]")
        print(
            f"Project {data['project_id']}  |  {data['files']} files, {data['folders']} folders, "
            f"{data['definitions']} Python definitions"
        )
        print(f"Initial inventory {data['baseline']}\nCurrent inventory {data['observed']}")
        print(f"Private registry {data['registry']}")
        print("No accepted or proposed revision. No active managed task.")
        print(
            f"{len(data['unknown_purposes'])} file purposes and {len(data['missing_contracts'])} "
            "function contracts need review. Validation remains open."
        )
        for issue in data["discrepancies"] + data["analysis_issues"]:
            print(f"  {issue}")
        if data["exclusions"]:
            print("Excluded paths: " + ", ".join(data["exclusions"]))
        if data["last_check"]:
            latest = data["last_check"]
            print(f"Last diagnostic check at {latest['time']} for {latest['fingerprint']}")
            print("Ran: " + ", ".join(latest["performed"]))
            print("Did not run: " + ", ".join(latest["not_run"]))
            ordinary = latest.get("ordinary", {})
            print("Ordinary tests: " + ordinary.get("status", "unknown"))
            if "reason" in ordinary:
                print(ordinary["reason"])
            if latest["fingerprint"] != data["observed"]:
                print("Previous check predates the current files.")
        print(data["next"])
    elif "host_controls" in data:
        print(
            f"Python {data['python']} on {data['platform']}, SQLite {data['sqlite']}, Git {data['git']}"
        )
        print(f"Host mode: {data['mode']}. {data['host_controls']}")
        if "probe_error" in data:
            print(f"Disposable access probe unavailable: {data['probe_error']}")
        else:
            print(f"Disposable access probe: {len(data['prevention'])} checks passed.")
        print(data["next"])
    else:
        print(json.dumps(data, indent=2, ensure_ascii=True))


def main():
    if sys.argv[1:2] == ["managed"]:
        from .managed_cli import main as managed_main

        return managed_main(sys.argv[2:])
    parser = argparse.ArgumentParser(prog="agentic-scaffold", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("managed", help="Create and operate a separate project with isolated workers.")
    for name, purpose in COMMANDS.items():
        command = sub.add_parser(name, help=purpose, description=purpose)
        command.add_argument(
            "--json", action="store_true", help="Print the full machine-readable report"
        )
        if name == "check":
            command.add_argument(
                "--run-trusted",
                action="store_true",
                help="Also run a trusted project's scripts/check.py in a restricted copy",
            )
        if name not in {"doctor", "proof", "exercise"}:
            command.add_argument("--project", type=Path, help="Explicit project root")
            command.add_argument("--state-home", type=Path, help="External owner-only state location")
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            report = doctor()
            code = 2
        elif args.command == "proof":
            report, code = access_proof(), 0
        elif args.command == "exercise":
            report, code = exercise(), 0
        else:
            report = inspect(
                args.command,
                project_root(args.project),
                args.state_home,
                run_tests=getattr(args, "run_trusted", False),
            )
            code = int(bool(report["discrepancies"] or report["analysis_issues"]))
            if args.command == "check" and not code:
                code = 1 if report["last_check"]["ordinary"]["status"] == "failed" else 2
    except (
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
        ValueError,
        Rejected,
        Unavailable,
        RuntimeError,
    ) as exc:
        message = {"error": str(exc), "command": args.command, "mandatory": False}
        print(json.dumps(message) if args.json else f"{args.command} failed: {exc}", file=sys.stderr)
        return 2 if isinstance(exc, Unavailable) else 1
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        display(report)
    return code
