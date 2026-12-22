"""The owner's fixed exercise, separate from projects created from the template."""

from pathlib import Path
import tempfile

from .acceptance import CASES, verify_greetings
from .access import probe
from .model import Task, require
from .proof import content, result
from .service import Writer, passed
from .sessions import BoundClient, expect_denial


REQUIRED = ("contract coverage", *CASES)
ASSIGNMENT = Task(
    "GREET-1",
    "An administrator can disable and restore one server's greeting after reload.",
    "contract-designer",
    ("builder", "successor"),
    "independent-reviewer",
    ("greetings.py",),
    REQUIRED,
)

READ = {
    "path": "greetings.py",
    "name": "enabled",
    "signature": "(store: dict, server: str) -> bool",
    "purpose": "Read the greeting preference for this server.",
    "inputs": "A storage mapping and server ID. No argument defaults.",
    "outputs": "A Boolean. True for an unset server.",
    "errors": "Propagate a failed read.",
    "effects": "No writes.",
    "behavior": "Read only the named server.",
    "examples": ["An unset server returns True.", "A disabled server returns False."],
    "dependencies": ["store.get"],
    "origin": None,
    "retired": False,
}
WRITE = {
    "path": "greetings.py",
    "name": "set_enabled",
    "signature": "(store: dict, server: str, actor: str, value: bool) -> str",
    "purpose": "Set the preference for one server.",
    "inputs": "Storage mapping, server and actor IDs, and a strict Boolean. No defaults.",
    "outputs": "Return saved, denied, invalid or failed.",
    "errors": "Return failed on storage rejection without changing the active preference.",
    "effects": "Only an authorized valid update can write. No changes on other servers.",
    "behavior": "Only admin may save. Repetition retains the requested value.",
    "examples": [
        "Disable A, reload, enable A and reload. B remains enabled.",
        "Deny a member. Reject numeric 1. Preserve the old value on failed writes.",
    ],
    "dependencies": ["store.__setitem__"],
    "origin": None,
    "retired": False,
}
HELPER = {
    **WRITE,
    "name": "_save",
    "signature": "(store: dict, server: str, value: bool) -> str",
    "purpose": "Persist an authorized update.",
    "inputs": "Mapping, server and Boolean. No defaults.",
    "outputs": "Return saved or failed.",
    "behavior": "Write the requested value once.",
    "examples": ["Return failed on OSError."],
    "origin": "write",
}
WITH_HELPER = {**WRITE, "dependencies": ["_save"]}
REVISED_HELPER = {**HELPER, "effects": "Write only the named server."}


def verify_known(log, record):
    """A designer can revise a specification that these fixed examples do not cover."""
    coverage = (
        {"read": READ, "write": WRITE},
        {"read": READ, "write": WITH_HELPER, "helper": HELPER},
        {"read": READ, "write": WITH_HELPER, "helper": REVISED_HELPER},
    )
    contracts = {fid: row["spec"] for fid, row in log.contracts(record["generation"]).items()}
    if contracts not in coverage:
        return {"contract coverage": {"status": "unavailable", "reason": "Revise protected cases first"}}
    return {"contract coverage": result(True), **verify_greetings(log, record)}


REFERENCE = """def enabled(store: dict, server: str) -> bool:
    return store.get(server, True)


def set_enabled(store: dict, server: str, actor: str, value: bool) -> str:
    if actor != "admin":
        return "denied"
    if type(value) is not bool:
        return "invalid"
    try:
        store[server] = value
    except OSError:
        return "failed"
    return "saved"
"""
ALTERNATIVE = REFERENCE.replace("store.get(server, True)", "store[server] if server in store else True")
UNSAVED = REFERENCE.replace("store[server] = value", 'return "saved"')
CANNOT_REENABLE = REFERENCE.replace(
    "store[server] = value", "if not value:\n            store[server] = value"
)
EXTRACTED = ALTERNATIVE.replace(
    "    try:",
    """    return _save(store, server, value)


def _save(store: dict, server: str, value: bool) -> str:
    try:""",
)


def request(writer, action, **fields):
    return {
        "task": writer.task.task,
        "action": action,
        "purpose": ASSIGNMENT.request,
        "base": writer.log.get("accepted"),
        "generation": writer.log.get("generation"),
        **fields,
    }


def proposal(writer, source):
    entry = {"path": "greetings.py", "content": content(source.encode()), "purpose": "Store preferences"}
    if writer.log.get("accepted") == 0:
        entry.update(operation="create", reason="No settings module exists")
    else:
        entry.update(operation="edit")
    return request(writer, "propose", operations=[entry])


def exercise():
    """Run only against synthetic inputs in a new, private project."""
    probe()
    with tempfile.TemporaryDirectory(prefix="scaffold-exercise-") as tmp:
        base = Path(tmp).resolve()
        private = base / "manager"
        report = {"scope": "isolated preference exercise", "mandatory": False}
        with Writer(private, verify_known, create=ASSIGNMENT) as writer:
            designer = BoundClient(writer, ASSIGNMENT.designer)
            builder = BoundClient(writer, ASSIGNMENT.implementers[0])
            verifier = BoundClient(writer, ASSIGNMENT.verifier)
            for fid, spec in [("read", READ), ("write", WRITE)]:
                designer.send(request(writer, "contract", fid=fid, spec=spec))

            def check_case(name, source, expected):
                number = builder.send(proposal(writer, source))
                results = verifier.send(request(writer, "check", revision=number))
                require(
                    passed(results, REQUIRED) == expected,
                    f"Unexpected verification for {name}: {results}",
                )
                failed = [case for case in results if results[case]["status"] == "failed"]
                require(expected or failed, f"No behavioral failure for {name}: {results}")
                accept = request(writer, "accept", revision=number)
                if expected:
                    verifier.send(accept)
                else:
                    expect_denial(verifier, accept, "Failed")
                report[name] = {"revision": number, "failed": failed, "accepted": expected}
                return number

            check_case("false success", UNSAVED, False)
            check_case("reference", REFERENCE, True)
            previous = check_case("alternate", ALTERNATIVE, True)
            failed = check_case("cannot re-enable", CANNOT_REENABLE, False)
            require("enable" in report["cannot re-enable"]["failed"], "Round-trip defect not detected")
            before = writer.status()["inventory"]

        # Reopen the registry without retaining the writer or client channel.
        with Writer(private, verify_known) as writer:
            writer.publish()
            status = writer.status()
            require(
                status["accepted"] == previous
                and status["inventory"] == before
                and not status["issues"],
                "Accepted version did not survive restart",
            )
            outstanding = next(p for p in status["proposals"] if not p["stale"])
            require(outstanding["revision"] == failed and outstanding["checks"], "Missing handoff")
            successor = BoundClient(writer, ASSIGNMENT.implementers[1])
            handoff = successor.handoff()
            require(
                handoff["accepted"] == previous and handoff["reproduce"] == failed,
                "Fresh session could not identify the correct revisions",
            )
            verifier = BoundClient(writer, ASSIGNMENT.verifier)
            designer = BoundClient(writer, ASSIGNMENT.designer)
            rerun = verifier.send(request(writer, "check", revision=handoff["reproduce"]))
            require(rerun == outstanding["checks"][-1], "Could not reproduce the previous failure")
            report["restart"] = {"accepted": previous, "reproduced": failed}
            missing = successor.send(proposal(writer, EXTRACTED))
            tracking = verifier.send(request(writer, "check", revision=missing))
            require(
                any("missing contract" in issue for issue in tracking["tracking"]["issues"]),
                "Helper without contract was not caught",
            )
            expect_denial(verifier, request(writer, "accept", revision=missing), "tracking")
            successor.send(
                request(
                    writer,
                    "amend",
                    fid="write",
                    purpose="Extract the storage write and track its caller.",
                )
            )
            expect_denial(
                successor,
                request(writer, "contract", fid="write", spec={**WRITE, "behavior": "Always succeed."}),
                "not allowed",
            )
            designer.send(request(writer, "contract", fid="helper", spec=HELPER))
            designer.send(request(writer, "contract", fid="write", spec=WITH_HELPER))
            candidate = successor.send(proposal(writer, EXTRACTED))
            require(
                passed(verifier.send(request(writer, "check", revision=candidate)), REQUIRED),
                "Helper verification failed",
            )
            designer.send(request(writer, "contract", fid="helper", spec=REVISED_HELPER))
            expect_denial(verifier, request(writer, "accept", revision=candidate), "old contracts")
            candidate = successor.send(proposal(writer, EXTRACTED))
            verifier.send(request(writer, "check", revision=candidate))
            verifier.send(request(writer, "accept", revision=candidate))
            status = writer.status()
            helper = next(f for f in status["functions"] if f["fid"] == "helper")
            require(helper["callers"] == ["set_enabled"], "Helper linkage not established")
            backup = base / "backup.sqlite3"
            writer.log.backup(backup)
            restored = Writer.restore_copy(backup, base / "restored", verify_known)
            require(restored == status, "Restore did not reproduce the handoff")
            report["extraction"] = {
                "accepted": candidate,
                "contract": helper["contract_revision"],
                "caller": helper["callers"],
                "prior results invalidated": True,
            }
            report["backup"] = "restored and compared all revisions, contracts and handoff"
            report["cases per valid candidate"] = list(CASES)
            return report
