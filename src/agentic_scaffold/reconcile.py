"""Check durable records, accepted exports and the current assignment before giving out work."""

import json

from .enrollment import MAX_FILES, MAX_TREE, prior_workers, release
from .inventory import compare_observations, scan
from .model import Rejected, alias, fingerprint, parent, path, require, text
from .publication import compare
from .service import passed
from .tracking import inspect_tree


def inventory(log, record):
    tree = record["tree"]
    require(len(tree) <= MAX_FILES, "Project exceeds 2048 paths")
    require(len({alias(name) for name in tree}) == len(tree), "Ambiguous inventory")
    require(len({row["id"] for row in tree.values()}) == len(tree), "Duplicate active identity")
    total = 0
    for name, entry in tree.items():
        folder = parent(path(name))
        require(folder == "." or tree.get(folder, {}).get("kind") == "directory", "Missing parent")
        text(entry["purpose"], "file purpose")
        text(entry["task"], "file assignment")
        text(entry["actor"], "file author")
        require(0 < entry["version"] <= record["id"], "Invalid file revision")
        require(entry["kind"] in ("file", "directory"), "Invalid file type")
        if entry["kind"] == "file":
            total += len(log.content(entry["hash"]))
            require(total <= MAX_TREE, "Project exceeds 32 MiB")


def check_transition(log, record):
    """Only paths named by the authorized operations can differ from the accepted base."""
    task, policy = log.assignment(record["task"])
    tree = record["tree"]
    if record["id"] == 0:
        require(
            record["base"] is None and not tree and not record["operations"], "Invalid initial revision"
        )
        return
    require(record["actor"] in task.implementers, "Unassigned author")
    require(
        log.db.execute("SELECT 1 FROM decisions WHERE revision=?", (record["base"],)).fetchone(),
        "Invalid proposal base",
    )
    original = log.snapshot(record["base"])["tree"]
    identities = {name: item["id"] for name, item in original.items()}
    observed = log.imported() if record["base"] == 0 else None
    if observed:
        require(policy["source"] == fingerprint(observed), "Unrecognized import")
        for name, item in observed["tree"].items():
            identities[name] = item["id"]
    touched = set()
    adopted = {}
    for op in record["operations"]:
        kind, source, file_id = op["operation"], op["path"], op["file_id"]
        text(op["purpose"], "operation purpose")
        if kind == "import":
            require(
                observed
                and op["source"] == observed["fingerprint"]
                and source not in adopted
                and identities.get(source) == file_id,
                "Bad import record",
            )
            adopted[source] = file_id
            continue
        require(kind in task.operations and source in task.editable, "Out-of-scope change")
        touched.add(source)
        if kind in ("mkdir", "create"):
            require(
                source not in identities and file_id not in identities.values(),
                "Occupied file identity",
            )
            identities[source] = file_id
        elif kind == "restore":
            historical = log.snapshot(op["from_revision"])["tree"][op["from_path"]]
            require(
                op["from_path"] in task.editable
                and historical["id"] == file_id
                and identities.get(source, file_id) == file_id,
                "Restore identity differs",
            )
            identities[source] = file_id
        else:
            require(identities.get(source) == file_id, "Changed identity")
            if kind in ("archive", "delete"):
                del identities[source]
            elif kind in ("rename", "move"):
                target = op["destination"]
                require(
                    target in task.editable and target not in identities, "Unauthorized destination"
                )
                identities[target] = identities.pop(source)
                touched.add(target)
    require(set(adopted) == (set(observed["tree"]) if observed else set()), "Incomplete adoption")
    require(
        identities == {name: item["id"] for name, item in tree.items()}, "Operation history differs"
    )
    for name, item in tree.items():
        if name in touched:
            require(
                item["actor"] == record["actor"]
                and item["version"] == record["id"]
                and item["task"] == record["task"],
                "Change attribution differs",
            )
        elif name in adopted:
            source = observed["tree"][name]
            require(
                item
                == {
                    **source,
                    "purpose": item["purpose"],
                    "version": record["id"],
                    "task": record["task"],
                },
                "Unassigned change to imported file",
            )
        else:
            require(item == original[name], "Unassigned change to existing file")


def registry(writer, *, full=False):
    log = writer.log
    writer._active()
    require(writer.policy.get("format") == 1, "Unsupported project format")
    require(
        log.get("task")
        == log.db.execute("SELECT task FROM assignments ORDER BY rowid DESC LIMIT 1").fetchone()[0],
        "Stale assignment pointer",
    )
    pointers = (
        ("generation", "contracts", "generation"),
        ("accepted", "decisions", "revision"),
        ("exported", "exports", "revision"),
    )
    for key, table, column in pointers:
        latest = log.db.execute(f"SELECT MAX({column}) FROM {table}").fetchone()[0]
        require(
            log.get(key) == (latest if latest is not None or key != "generation" else 0),
            f"Stale {key} pointer",
        )
    observed = log.imported()
    require(
        (fingerprint(observed) if observed else None) == writer.policy["source"],
        "Imported observation missing or changed",
    )
    if observed and (full or log.get("accepted") == 0):
        defs, issues = inspect_tree(observed["tree"], log.content, {})
        require(
            defs == observed["functions"] and issues == observed["issues"], "Import registry differs"
        )
    for worker in (prior_workers(log) if full else writer.policy["workers"]).values():
        log.content(worker["digest"])
    if full:
        require(
            log.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "Registry integrity check failed",
        )
        require(not log.db.execute("PRAGMA foreign_key_check").fetchall(), "Registry links failed")
        for row in log.db.execute("SELECT hash FROM objects"):
            log.content(row[0])
        for row in log.db.execute("SELECT * FROM evidence"):
            log.validate_evidence(row)
    revisions = (
        [row[0] for row in log.db.execute("SELECT id FROM revisions ORDER BY id")]
        if full
        else [log.get("accepted")]
    )
    for number in revisions:
        record = log.snapshot(number)
        writer._consistent(record)
        inventory(log, record)
        check_transition(log, record)
    previous = None
    for decision in log.db.execute("SELECT * FROM decisions ORDER BY revision"):
        record = log.snapshot(decision["revision"])
        require(record["base"] == previous, "Accepted chain differs")
        previous = record["id"]
        if not previous:
            continue
        assignment, _ = log.assignment(record["task"])
        checks = log.db.execute(
            "SELECT * FROM evidence WHERE revision=? ORDER BY id", (previous,)
        ).fetchall()
        for row in checks:
            log.validate_evidence(row)
        require(
            not record["issues"]
            and not log.unfinished(previous)
            and checks
            and checks[-1]["id"] == decision["evidence"]
            and all(
                row["verifier"] == assignment.verifier
                and row["seal"] == record["seal"]
                and passed(json.loads(row["results"]), assignment.checks)
                for row in checks
            ),
            "Accepted evidence differs",
        )


def export_issues(writer, *, full=False):
    output, log = writer.publication, writer.log
    issues = output.audit()
    exported = log.get("exported")
    expected = {str(row[0]) for row in log.db.execute("SELECT revision FROM exports")}
    expected.add(str(log.get("accepted")))
    for item in output.work.iterdir():
        if item.name not in expected and not item.name.startswith("pending-"):
            issues.append(f"Unexpected export: {item.name}")
    if exported is not None:
        record = log.snapshot(exported)
        root = output.worktree(exported)
        if issues and root.is_dir() and not root.is_symlink():
            observed = scan(root)
            before = {"inventory": {}, "functions": record["functions"]}
            changes = compare_observations(before, {**observed, "inventory": {}})
            issues.extend(changes)
            issues.extend(
                item for item in observed["issues"] if not item.startswith("Missing scaffold.toml.")
            )
    if full:
        for row in log.db.execute("SELECT revision FROM exports ORDER BY revision"):
            if row[0] != exported:
                tree = log.snapshot(row[0])["tree"]
                issues.extend(
                    f"Export {row[0]}: {issue}" for issue in compare(output.worktree(row[0]), tree)
                )
        try:
            output.git("fsck", "--full", "--strict", "--no-dangling")
            if output.git("for-each-ref", "--format=%(refname)") != "refs/heads/main":
                issues.append("Unexpected Git references in private history")
            if output.git("symbolic-ref", "HEAD") != "refs/heads/main":
                issues.append("Private Git HEAD does not name main")
        except Rejected as exc:
            issues.append(str(exc))
    return issues


def state(writer, *, full=False, audit=False):
    """Caller holds a stable database snapshot. Only the owner sees private case results."""
    errors = []
    try:
        registry(writer, full=full)
    except (Rejected, ValueError, TypeError, KeyError) as exc:
        errors.append(f"Registry: {exc}")
    report = writer.status()
    previous = writer.log.get("audit_findings", [])
    errors.extend(export_issues(writer, full=full or bool(previous)))
    if writer.policy["release"] != release():
        errors.append(
            "Installed manager or Python changed. Review a new assignment before running workers."
        )
    log = writer.log
    if audit and errors != previous:
        kind = "audit discrepancies" if errors else "audit reconciled"
        log.event(kind, "owner", report["accepted"], findings=errors, previous=previous)
        log.put("audit_findings", errors)
        row = log.db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 1").fetchone()
        report["history"].append({**dict(row), "detail": json.loads(row["detail"])})
    accepted = report["accepted"]
    current = log.snapshot(accepted)
    report["issues"] = list(dict.fromkeys([*report["issues"], *errors]))
    report["discrepancies"] = errors
    report["synchronized"] = report["accepted"] == report["exported"] and not errors
    report["accepted_checks"] = [
        json.loads(row[0])
        for row in log.db.execute(
            "SELECT results FROM evidence WHERE revision=? ORDER BY id", (accepted,)
        )
    ]
    report["checks_current"] = bool(
        accepted
        and not errors
        and current["task"] == writer.task.task
        and current["generation"] == report["generation"]
    )
    report["release"] = writer.policy["release"]
    report["runtime"] = writer.policy["runtime"]
    report["assignments"] = [
        {"task": row["task"], "base": row["base"], "reason": row["reason"], "created": row["created"]}
        for row in log.db.execute("SELECT * FROM assignments ORDER BY rowid")
    ]
    report["contract_history"] = [
        {**dict(row), "spec": json.loads(row["spec"])}
        for row in log.db.execute("SELECT * FROM contracts ORDER BY generation")
    ]
    report["function_history"] = [
        {"revision": row[0], "functions": log.snapshot(row[0])["functions"]}
        for row in log.db.execute("SELECT revision FROM decisions ORDER BY revision")
    ]
    report["accepted_revision"] = {
        "id": accepted,
        "seal": current["seal"],
        "task": current["task"],
        "generation": current["generation"],
    }
    report["imports"] = log.imported()
    report["worker_ids"] = writer.policy["workers"]
    outstanding = {}
    for event in report["history"]:
        token = event["detail"].get("session")
        if event["kind"] == "session launched":
            outstanding[token] = event
        elif event["kind"] in ("session recorded", "session failed"):
            outstanding.pop(token, None)
    report["unfinished_sessions"] = list(outstanding.values())
    report["git"] = [
        {"revision": row["revision"], "head": row["head"]}
        for row in log.db.execute("SELECT * FROM exports ORDER BY revision")
    ]
    report["next"] = next_action(report)
    return report


def next_action(report):
    if report["discrepancies"]:
        return "Preserve the project. Inspect the reported discrepancies before resuming."
    for proposal in reversed(report["proposals"]):
        if proposal["stale"]:
            continue
        if proposal["issues"]:
            return f"Correct the tracking issues in revision {proposal['revision']}."
        if proposal["unfinished_checks"]:
            return (
                f"Revision {proposal['revision']} has an unfinished check. If interrupted, resubmit it."
            )
        if not proposal["checks"]:
            return f"Run the assigned verifier on revision {proposal['revision']}."
        if all(passed(check, report["assignment"]["checks"]) for check in proposal["checks"]):
            return f"Review the evidence for revision {proposal['revision']} before accepting."
        return f"Correct or replace failed revision {proposal['revision']}. Keep its evidence."
    if report["observation"]:
        return "Review every imported path and submit the purposes with the first proposal."
    if not report["checks_current"]:
        return "Review existing work and contracts. Submit the assigned changes for fresh verification."
    return (
        "The accepted revision has current checks. Review the request before starting another change."
    )
