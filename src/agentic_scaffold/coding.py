"""Derive a one-file job from the owner's records and check the VM adapter's reply."""

from .acceptance import CASES
from .local_model import MAX_SOURCE
from .model import exact, fingerprint, require
from .reconcile import state
from .vm import b64, parse_json


def _source(log, tree, name):
    entry = tree.get(name)
    if entry is None:
        return None
    require(entry["kind"] == "file", "Expected an assigned file")
    content = log.content(entry["hash"])
    require(len(content) <= MAX_SOURCE, "Assigned source exceeds the coding client limit")
    return content.decode("utf-8")


def _failure(writer, package, revision, name):
    # Use the writer's normal candidate and evidence checks. Neither the model nor the
    # adapter chooses the revision or supplies a failure report.
    log = writer.log
    record = writer._candidate({
        "action": "check", "task": package["task"], "base": package["base"],
        "generation": package["generation"], "revision": revision,
        "purpose": "Read the current failed candidate.",
    })
    ops = record["operations"]
    require(
        len(ops) == 1 and ops[0]["path"] == name and ops[0]["operation"] in ("create", "edit"),
        "Repair requires one change to the assigned file",
    )
    row = log.db.execute(
        "SELECT * FROM evidence WHERE revision=? ORDER BY id DESC LIMIT 1", (revision,)
    ).fetchone()
    require(row and not log.unfinished(revision), "Repair needs a completed independent check")
    log.validate_evidence(row)
    require(row["seal"] == record["seal"] and row["verifier"] == writer.task.verifier,
            "Wrong verification evidence for repair")
    checks = parse_json(row["results"])
    require(any(c["status"] == "failed" for c in checks.values()),
            "Repair requires a failed check")
    # Only the public scenario labels may leave the verifier. Never pass case names,
    # inputs, expected results, console output, stack traces or owner paths.
    failures = {
        step for case, result in checks.items()
        if writer.policy["cases"].get(case, {}).get("kind") == "preferences"
        for step, detail in result.get("steps", {}).items()
        if step in CASES and detail["status"] == "failed"
    }
    return {
        "revision": revision,
        "source": _source(log, record["tree"], name),
        "failed_steps": sorted(failures),
    }


def handoff(writer, principal, agent, repair):
    report = state(writer)
    require(not report["discrepancies"], "Resolve project discrepancies before assigning work")
    require(not report["observation"], "Review and accept the import before using a model")
    name = agent["path"]
    tree = report["inventory"]
    operation = "edit" if name in tree else "create"
    require(report["checks_current"] or operation in writer.task.operations,
            "Required file operation is outside the assignment")
    specs = {fid: row["spec"] for fid, row in report["contracts"].items()}
    require({fid: fingerprint(spec) for fid, spec in specs.items()} == writer.policy["contracts"],
            "The owner must approve the current contracts before model access")
    assigned = [s for s in specs.values() if s["path"] == name and not s["retired"]]
    require(assigned, "No active contracts for the assigned file")
    package = {
        "project": report["project"],
        "worker": principal,
        "role": writer.task.role(principal),
        "task": writer.task.task,
        "intent": "code",
        "base": report["accepted"],
        "generation": report["generation"],
        "view_revision": repair if repair is not None else report["accepted"],
        "inventory": sorted(tree),
    }
    # Build this allowlist independently of the general worker handoff.
    job = {
        "request": writer.task.request,
        "path": name,
        "contracts": assigned,
        "source": _source(writer.log, tree, name),
        "checks_current": report["checks_current"],
    }
    if repair is not None:
        require(not report["checks_current"], "The assignment already passed")
        job["failed_candidate"] = _failure(writer, package, repair, name)
    return package, job


def confirm(message, reply, inventory):
    """An adapter cannot substitute another action, destination, purpose or file."""
    exact(message, "action purpose operations" if reply["action"] == "propose" else "action purpose")
    require(message["action"] == reply["action"] and message["purpose"] == reply["purpose"],
            "Worker changed the model's request")
    if reply["action"] == "report":
        return
    operations = message["operations"]
    require(isinstance(operations, list) and len(operations) == 1, "Expected one file operation")
    op = operations[0]
    name = reply["path"]
    require(
        isinstance(op, dict) and op.get("path") == name
        and op.get("operation") == ("edit" if name in inventory else "create")
        and op.get("purpose") == reply["purpose"]
        and op.get("content") == b64(reply["source"].encode("utf-8")),
        "Worker changed the model's proposed file",
    )
