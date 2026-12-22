"""A trusted writer for owner-launched sessions.

The client sends one JSON request. Its identity and assignment come from
the parent end of the private pipe. There is no standalone write command.
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import uuid

from .changes import apply_batch
from .journal import Journal
from .model import Task, Rejected, encode, exact, fingerprint, require, text
from .publication import Publication, compare, materialize
from .tracking import inspect_tree, validate_spec


def uninterrupted(stage):
    pass


def seal(record, assignment, contracts):
    return fingerprint(
        {
            "assignment": asdict(assignment),
            "contracts": contracts,
            **{
                key: record[key]
                for key in (
                    "id",
                    "base",
                    "generation",
                    "actor",
                    "task",
                    "operations",
                    "tree",
                    "functions",
                    "issues",
                )
            },
        }
    )


def passed(results, required):
    return (
        isinstance(results, dict)
        and set(results) == set(required)
        and all(isinstance(row, dict) and row.get("status") == "passed" for row in results.values())
    )


class Writer:
    def __init__(
        self,
        base: Path,
        verify,
        *,
        create: Task | None = None,
        checkpoint=uninterrupted,
        policy=None,
        objects=None,
        observation=None,
    ):
        self.base = base
        self.verify = verify
        self.checkpoint = checkpoint
        if create:
            base.mkdir(mode=0o700)
        self.log = Journal(base / "private.sqlite3", create=create is not None)
        self.publication = Publication(base, self.log)
        try:
            if create:
                self.publication.initialize()
                self.task = create
                with self.log.transaction():
                    self.log.put("project", uuid.uuid4().hex)
                    self.log.put("generation", 0)
                    self._install(create, policy or {}, objects or {}, 0, "Initial assignment")
                    if observation is not None:
                        self.log.db.execute(
                            "INSERT INTO imports(id,observation,fingerprint) VALUES(1,?,?)",
                            (encode(observation), fingerprint(observation)),
                        )
                        self.log.event(
                            "observed",
                            "owner",
                            0,
                            source=observation["source"],
                            paths=len(observation["tree"]),
                            approval="unreviewed",
                        )
                    self._record(0, None, "owner", [], {})
                    self.log.db.execute("INSERT INTO decisions(revision) VALUES (0)")
                    self.log.put("accepted", 0)
                    self.log.event("empty project", "owner", 0)
                self.publication.publish(uninterrupted)
            else:
                config = self.log.get("task")
                require(config, "No task record")
                self.task, self.policy = self.log.assignment(config)
        except BaseException:
            self.log.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.log.close()

    def _install(self, task, policy, objects, base, reason):
        require(task.authority == (fingerprint(policy) if policy else ""), "Incorrect assignment seal")
        require(
            not self.log.db.execute("SELECT 1 FROM assignments WHERE task=?", (task.task,)).fetchone(),
            "Task identifier has already been used",
        )
        for checksum, data in objects.items():
            require(self.log.store(data) == checksum, "Enrollment object differs")
        receipt = fingerprint([asdict(task), policy, base, text(reason, "reason")])
        self.log.db.execute(
            "INSERT INTO assignments(task,assignment,policy,base,reason,fingerprint) "
            "VALUES(?,?,?,?,?,?)",
            (task.task, encode(asdict(task)), encode(policy), base, reason, receipt),
        )
        self.log.put("task", task.task)
        self.log.event(
            "assigned", "owner", base, task=task.task, reason=reason, authority=task.authority
        )
        self.policy = policy

    def _active(self):
        require(self.log.get("task") == self.task.task, "Stale assignment")
        require(self.log.assignment(self.task.task) == (self.task, self.policy), "Assignment changed")

    def assign(self, task, policy, objects, *, previous, base, generation, reason):
        """Owner-only. Never dispatch an assignment change from a client message."""
        with self.log.transaction():
            self._active()
            require(previous == self.task.task, "Stale assignment")
            self._current({"base": base, "generation": generation})
            self._consistent(self.log.snapshot(base))
            require(not self.publication.audit(), "Fix the pending export or discrepancy first")
            self._install(task, policy, objects, base, reason)
        self.task = task

    def observation(self):
        if self.log.get("accepted") == 0:
            return self.log.imported()
        return None

    def _record(self, number, base, actor, operations, tree):
        contracts = self.log.contracts()
        functions, issues = inspect_tree(tree, self.log.content, contracts)
        record = {
            "id": number,
            "base": base,
            "actor": actor,
            "task": self.task.task,
            "operations": operations,
            "tree": tree,
            "functions": functions,
            "issues": issues,
            "generation": self.log.get("generation"),
        }
        if self.task.authority:
            from .reconcile import inventory, check_transition

            inventory(self.log, record)
            check_transition(self.log, record)
        self.log.db.execute(
            "INSERT INTO revisions(id,base,generation,actor,task,operations,tree,functions,issues,seal) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                number,
                base,
                record["generation"],
                actor,
                self.task.task,
                encode(operations),
                encode(tree),
                encode(functions),
                encode(issues),
                seal(record, self.task, contracts),
            ),
        )
        self.log.event("proposal", actor, number, base=base, issues=issues)

    def _current(self, request):
        require(
            type(request.get("base")) is int and request["base"] == self.log.get("accepted"),
            "Stale base revision",
        )
        require(
            type(request.get("generation")) is int
            and request["generation"] == self.log.get("generation"),
            "Stale contract generation",
        )

    def _contract(self, principal, request):
        exact(request, "action task base generation fid spec purpose")
        self._current(request)
        fid = text(request["fid"], "function identifier")
        spec = request["spec"]
        contracts = self.log.contracts()
        validate_spec(spec, self.task, contracts)
        existing = contracts.get(fid)
        require(not existing or not existing["spec"]["retired"], "Retired identity cannot be reused")
        if existing:
            require(
                existing["spec"]["path"] in self.task.editable + self.task.designable,
                "Existing contract is outside assignment",
            )
            require(existing["spec"]["origin"] == spec["origin"], "Extraction origin cannot change")
        require(existing or not spec["retired"], "Unknown function to retire")
        require(not existing or existing["spec"] != spec, "Unchanged contract")
        require(spec["origin"] != fid, "Self extraction is invalid")
        for other, row in contracts.items():
            item = row["spec"]
            if other != fid and not item["retired"]:
                require(
                    (spec["path"], spec["name"]) != (item["path"], item["name"]),
                    "Ambiguous contract binding",
                )
        version = existing["version"] + 1 if existing else 1
        generation = self.log.get("generation") + 1
        self.log.db.execute(
            "INSERT INTO contracts VALUES(?,?,?,?,?,?,?)",
            (generation, fid, version, principal, encode(spec), self.task.task, request["purpose"]),
        )
        self.log.put("generation", generation)
        # Invalidate all checks. Static caller discovery is incomplete.
        self.log.event(
            "contract",
            principal,
            request["base"],
            fid=fid,
            version=version,
            generation=generation,
            purpose=request["purpose"],
            recheck="whole project",
        )
        return generation

    def _contracts(self, principal, request):
        exact(request, "action task base generation entries purpose")
        self._current(request)
        entries = request["entries"]
        require(isinstance(entries, list) and 1 <= len(entries) <= 500, "Expected 1 to 500 contracts")
        seen = set()
        for item in entries:
            exact(item, "fid spec")
            fid = text(item["fid"], "function identifier")
            require(fid not in seen, "Duplicate function identifier in batch")
            seen.add(fid)
            self._contract(
                principal,
                {
                    "action": "contract",
                    "task": request["task"],
                    "base": request["base"],
                    "generation": self.log.get("generation"),
                    "purpose": request["purpose"],
                    **item,
                },
            )
        return self.log.get("generation")

    def _propose(self, principal, request):
        observation = self.observation()
        exact(
            request,
            "action task base generation operations purpose" + (" adopt" if observation else ""),
        )
        self._current(request)
        require(not self.publication.audit(), "Fix the pending export or discrepancy first")
        current = self.log.snapshot(request["base"])
        self._consistent(current)
        number = self.log.db.execute("SELECT MAX(id)+1 FROM revisions").fetchone()[0]
        adopted = []
        if observation:
            purposes = request["adopt"]
            require(
                isinstance(purposes, dict) and set(purposes) == set(observation["tree"]),
                "Supply a reviewed purpose for every imported path",
            )
            imported = {}
            for name, entry in sorted(observation["tree"].items()):
                purpose = text(purposes[name], "imported file or folder purpose")
                imported[name] = {
                    **entry,
                    "purpose": purpose,
                    "version": number,
                    "task": self.task.task,
                }
                adopted.append(
                    {
                        "operation": "import",
                        "path": name,
                        "purpose": purpose,
                        "file_id": entry["id"],
                        "source": observation["fingerprint"],
                    }
                )
            current = {**current, "tree": imported}
        changes = request["operations"]
        if changes == []:
            require(
                observation
                or current["generation"] != request["generation"]
                or current["task"] != self.task.task
                or self._needs_retry(current),
                "No change to validate",
            )
            tree, history = current["tree"], []
        else:
            tree, history = apply_batch(self.log, self.task, principal, current, number, changes)
        self.checkpoint("objects")
        self._record(number, current["id"], principal, adopted + history, tree)
        self.log.event("submitted", principal, number, purpose=request["purpose"])
        self.checkpoint("recorded")
        return number

    def _needs_retry(self, current):
        # An infrastructure failure requires fresh evidence on a new proposal.
        return (
            self.log.db.execute(
                "SELECT 1 FROM revisions JOIN attempts ON revisions.id=attempts.revision "
                "WHERE revisions.base=? AND revisions.task=? AND revisions.generation=? LIMIT 1",
                (current["id"], self.task.task, self.log.get("generation")),
            ).fetchone()
            is not None
        )

    def _consistent(self, record):
        contracts = self.log.contracts(record["generation"])
        assignment, _ = self.log.assignment(record["task"])
        require(record["seal"] == seal(record, assignment, contracts), "Registry fingerprint differs")
        observed, problems = inspect_tree(record["tree"], self.log.content, contracts)
        require(
            observed == record["functions"] and problems == record["issues"],
            "Function registry differs from content",
        )

    def _candidate(self, request):
        exact(request, "action task base generation revision purpose")
        self._current(request)
        require(type(request["revision"]) is int, "Invalid candidate")
        record = self.log.snapshot(request["revision"])
        require(record["task"] == self.task.task, "Proposal uses old assignment")
        require(record["base"] == request["base"], "Competing proposal already accepted")
        require(record["generation"] == request["generation"], "Proposal uses old contracts")
        require(record["actor"] in self.task.implementers, "Author no longer assigned")
        self._consistent(self.log.snapshot(request["base"]))
        observed = self.observation()
        adoptions = {}
        for op in record["operations"]:
            if op["operation"] == "import":
                require(observed and op["source"] == observed["fingerprint"], "Unexpected import")
                adoptions[op["path"]] = op["file_id"]
                continue
            require(op["operation"] in self.task.operations, "Operation no longer allowed")
            for key in ("path", "destination", "from_path"):
                require(key not in op or op[key] in self.task.editable, "Path no longer assigned")
        expected = {name: row["id"] for name, row in observed["tree"].items()} if observed else {}
        require(adoptions == expected, "Unreviewed import")
        self._consistent(record)
        if self.task.authority:
            from .reconcile import inventory, check_transition

            inventory(self.log, record)
            check_transition(self.log, record)
        require(not self.publication.audit(), "Unresolved working copy discrepancy")
        return record

    def _check(self, principal, request, session):
        # Reserve this attempt durably, then release the lock while a VM runs.
        # Concurrent acceptance must see every reservation, even after a crash.
        token = uuid.uuid4().hex
        with self.log.transaction():
            self._active()
            record = self._candidate(request)
            revision = record["id"]
            require(principal != record["actor"], "Author cannot verify")
            self.log.db.execute(
                "INSERT INTO attempts(token,revision,seal,verifier) VALUES(?,?,?,?)",
                (token, revision, record["seal"], principal),
            )
            self.log.event("verification started", principal, revision, attempt=token)
        self.checkpoint("checking")
        if record["issues"]:
            results = {"tracking": {"status": "failed", "issues": record["issues"]}}
        else:
            try:
                results = self.verify(self.log, record)
            except Exception as exc:
                results = {"runner": {"status": "unavailable", "detail": str(exc)[:500]}}
        stale = None
        with self.log.transaction():
            attempt = self.log.db.execute("SELECT * FROM attempts WHERE token=?", (token,)).fetchone()
            receipt = fingerprint([dict(attempt), results])
            self.log.db.execute(
                "INSERT INTO evidence(revision,seal,verifier,results,attempt,fingerprint) VALUES(?,?,?,?,?,?)",
                (revision, record["seal"], principal, encode(results), token, receipt),
            )
            try:
                self._active()
                require(
                    self._candidate(request)["seal"] == record["seal"],
                    "Candidate changed during checks",
                )
            except Rejected as exc:
                stale = str(exc)
            self.log.event(
                "checked",
                principal,
                revision,
                passed=passed(results, self.task.checks),
                receipt=receipt,
                stale=stale,
            )
            if session and not stale:
                self.log.event(
                    "session recorded",
                    principal,
                    request["base"],
                    session=session,
                    action="check",
                    message=fingerprint(request),
                )
        if stale:
            raise Rejected(stale)
        return results

    def _accept(self, principal, request):
        record = self._candidate(request)
        require(not record["issues"], "Resolve tracking issues")
        require(record["actor"] != principal, "Author cannot accept")
        revision = record["id"]
        require(not self.log.unfinished(revision), "Unfinished verification. Submit a fresh proposal.")
        rows = self.log.db.execute(
            "SELECT * FROM evidence WHERE revision=? ORDER BY id DESC", (revision,)
        ).fetchall()
        require(rows, "Missing verification")
        for row in rows:
            self.log.validate_evidence(row)
            require(
                row["seal"] == record["seal"] and row["verifier"] == principal, "Stale verification"
            )
            require(
                passed(json.loads(row["results"]), self.task.checks),
                "Failed, missing, inconsistent or unavailable checks. Submit a corrected proposal.",
            )
        self.log.db.execute(
            "INSERT INTO decisions(revision,evidence) VALUES (?,?)", (revision, rows[0]["id"])
        )
        self.log.put("accepted", revision)
        self.log.event("accepted", principal, revision, evidence=rows[0]["id"], export="pending")
        self.checkpoint("decision")
        return revision

    def request(self, principal, request, *, session=None):
        """Called by the owner end of a bound pipe, never by an untrusted process."""
        try:
            role = self.task.role(principal)
            require(
                isinstance(request, dict) and request.get("task") == self.task.task, "Wrong assignment"
            )
            action = text(request.get("action"), "action")
            text(request.get("purpose"), "purpose")
            if action == "check" and role == "verifier":
                return self._check(principal, request, session)
            with self.log.transaction():
                self._active()
                if action == "contract" and role == "designer":
                    result = self._contract(principal, request)
                elif action == "contracts" and role == "designer":
                    result = self._contracts(principal, request)
                elif action == "amend" and role == "implementer":
                    exact(request, "action task base generation fid purpose")
                    self._current(request)
                    require(
                        text(request["fid"], "function identifier") in self.log.contracts(),
                        "Unknown function",
                    )
                    current = self.log.snapshot(request["base"])
                    callers = [
                        fn["callers"] for fn in current["functions"] if fn.get("fid") == request["fid"]
                    ]
                    self.log.event(
                        "amendment requested",
                        principal,
                        request["base"],
                        fid=request["fid"],
                        reason=request["purpose"],
                        callers=callers,
                        recheck="whole project",
                    )
                    result = "requested"
                elif action == "report":
                    exact(request, "action task base generation purpose")
                    self._current(request)
                    self.log.event(
                        "report",
                        principal,
                        request["base"],
                        task=self.task.task,
                        finding=request["purpose"],
                    )
                    result = "recorded"
                elif action == "propose" and role == "implementer":
                    result = self._propose(principal, request)
                elif action == "accept" and role == "verifier":
                    result = self._accept(principal, request)
                else:
                    raise Rejected("Action not allowed for this assignment")
                if session:
                    self.log.event(
                        "session recorded",
                        principal,
                        request["base"],
                        session=session,
                        action=action,
                        message=fingerprint(request),
                    )
        except Rejected as exc:
            self.log.event("denied", principal, reason=str(exc))
            raise
        if action == "propose":
            self.checkpoint("proposed")
        if action == "accept":
            self.checkpoint("accepted")
            self.publish()
        return result

    def publish(self):
        try:
            return self.publication.publish(self.checkpoint)
        except (OSError, Rejected, sqlite3.Error) as exc:
            self.log.event("export interrupted", "writer", self.log.get("accepted"), reason=str(exc))
            raise

    @classmethod
    def restore_copy(cls, archive, destination, verify):
        """Rebuild a private project from a trusted backup into a new directory."""
        destination.mkdir(mode=0o700)
        backup = Journal(archive)
        try:
            backup.backup(destination / "private.sqlite3")
        finally:
            backup.close()
        with cls(destination, verify) as restored:
            output = restored.publication
            output.initialize()
            previous = None
            for row in restored.log.db.execute("SELECT * FROM exports ORDER BY revision"):
                revision = row["revision"]
                record = restored.log.snapshot(revision)
                restored._consistent(record)
                work = output.worktree(revision)
                materialize(restored.log, record["tree"], work)
                require(not compare(work, record["tree"]), "Restored working copy differs")
                head = output.commit(revision, record["tree"], previous)
                require(head == row["head"], "Restored Git tree differs")
                output.git("update-ref", "refs/heads/main", head, previous or "0" * len(head))
                previous = head
            restored.publish()
            return restored.status()

    def _file_history(self):
        history = {}
        for row in self.log.db.execute("SELECT revision FROM decisions ORDER BY revision"):
            record = self.log.snapshot(row[0])
            for op in record["operations"]:
                status = {"archive": "archived", "delete": "deleted"}.get(op["operation"], "current")
                history.setdefault(op["file_id"], []).append(
                    {
                        **op,
                        "revision": row[0],
                        "task": record["task"],
                        "actor": record["actor"],
                        "created": record["created"],
                        "status": status,
                    }
                )
        return history

    def status(self):
        current = self.log.snapshot(self.log.get("accepted"))
        issues = self.publication.audit()
        try:
            self._consistent(current)
        except Rejected as error:
            issues.append(str(error))
        generation = self.log.get("generation")
        if current["generation"] != generation:
            issues.append("Contracts changed. Recheck all functions and callers.")
        if current["task"] != self.task.task:
            issues.append("Assignment changed. Check the project against the new requirements.")
        observed = self.observation()
        if observed:
            issues.append("Imported files await purpose review, contract review and verification.")
        pending = []
        for row in self.log.db.execute(
            "SELECT * FROM revisions WHERE id NOT IN (SELECT revision FROM decisions) ORDER BY id"
        ):
            record = self.log.snapshot(row["id"])
            evidence = self.log.db.execute(
                "SELECT results FROM evidence WHERE revision=? ORDER BY id", (row["id"],)
            ).fetchall()
            pending.append(
                {
                    "revision": row["id"],
                    "base": row["base"],
                    "author": row["actor"],
                    "task": row["task"],
                    "generation": row["generation"],
                    "issues": record["issues"],
                    "operations": record["operations"],
                    "functions": record["functions"],
                    "stale": (
                        row["generation"] != generation
                        or row["base"] != current["id"]
                        or row["task"] != self.task.task
                    ),
                    "checks": [json.loads(item[0]) for item in evidence],
                    "unfinished_checks": self.log.unfinished(row["id"]),
                }
            )
        return {
            "project": self.log.get("project"),
            "assignment": asdict(self.task),
            "accepted": current["id"],
            "exported": self.log.get("exported"),
            "issues": issues,
            "inventory": current["tree"],
            "observation": observed,
            "functions": current["functions"],
            "file_history": self._file_history(),
            "preserved_staging": self.log.get("preserved", []),
            "contracts": self.log.contracts(),
            "generation": generation,
            "proposals": pending,
            "history": [
                {**dict(row), "detail": json.loads(row["detail"])}
                for row in self.log.db.execute("SELECT * FROM events ORDER BY id")
            ],
            "next": (
                "Reconcile outstanding findings."
                if issues
                else "Review the latest proposal and required checks."
                if any(not p["stale"] for p in pending)
                else "Inspect the assignment and the accepted inventory."
            ),
        }
