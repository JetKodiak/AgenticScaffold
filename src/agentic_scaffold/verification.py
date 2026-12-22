"""Run independent cases against exact proposal bytes. Compare replies on the owner side."""

import base64
import re
from pathlib import PurePosixPath

from .acceptance import STEPS
from .drivers import DRIVER
from .isolation import Unavailable
from .model import Rejected, encode, exact, fingerprint, path, require, text
from .vm import b64, parse_json


def sha(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value), "Invalid SHA-256")


def validate_cases(contracts, cases):
    require(isinstance(contracts, dict) and len(contracts) <= 2048, "Invalid expected contracts")
    for fid, value in contracts.items():
        text(fid, "function identifier")
        sha(value)
    require(isinstance(cases, dict) and 1 <= len(cases) <= 100, "Expected 1 to 100 required checks")
    for name, case in cases.items():
        require(
            text(name, "check") not in {"contract coverage", "runner", "tracking"},
            "Reserved check name",
        )
        require(isinstance(case, dict), "Expected check details")
        kind = case.get("kind")
        if kind == "file":
            exact(case, "kind path expect")
            path(case["path"])
            if case["expect"] not in ("absent", "directory"):
                sha(case["expect"])
            continue
        if kind == "replacement":
            exact(case, "kind path before after")
            path(case["path"])
            require(
                text(case["before"], "old text") != text(case["after"], "new text"),
                "Expected a change to the reviewed section",
            )
            continue
        if kind == "module":
            exact(case, "kind module name expect")
            require(path(case["module"]).endswith(".py"), "Expected Python module")
            attribute = text(case["name"], "module attribute")
            require(
                attribute.isidentifier() and not attribute.startswith("__"),
                "Expected one module variable name",
            )
            continue
        if kind == "preferences":
            exact(case, "kind covers")
        elif kind == "project":
            exact(case, "kind count covers")
            require(type(case["count"]) is int and case["count"] > 0, "Expected positive test count")
        elif kind == "call":
            exact(case, "kind module name args kwargs expect covers")
            require(path(case["module"]).endswith(".py"), "Expected Python module")
            require(
                all(s.isidentifier() for s in text(case["name"], "function").split(".")),
                "Invalid call target",
            )
            require(
                isinstance(case["args"], list) and isinstance(case["kwargs"], dict),
                "Expected positional and named arguments",
            )
            expected = case["expect"]
            require(
                isinstance(expected, dict) and set(expected) in ({"return"}, {"raises"}),
                "Specify one return value or exception",
            )
            if "raises" in expected:
                text(expected["raises"], "exception")
        elif kind == "script":
            exact(case, "kind path args expect covers")
            require(path(case["path"]).endswith(".py"), "Expected Python script")
            require(
                isinstance(case["args"], list) and all(isinstance(x, str) for x in case["args"]),
                "Invalid script arguments",
            )
            exact(case["expect"], "stdout stderr exit")
            require(
                type(case["expect"]["exit"]) is int
                and all(isinstance(case["expect"][k], str) for k in ("stdout", "stderr")),
                "Invalid expected script outcome",
            )
        elif kind == "unittest":
            exact(case, "kind directory tests covers")
            path(case["directory"])
            names = case["tests"]
            require(
                isinstance(names, list)
                and names
                and all(text(s, "test name") for s in names)
                and len(names) == len(set(names)),
                "Provide distinct required test IDs",
            )
        else:
            raise Rejected("Unknown verification kind")
        coverage = case["covers"]
        require(
            isinstance(coverage, list)
            and all(text(fid, "covered function") in contracts for fid in coverage)
            and len(coverage) == len(set(coverage)),
            "Check references unknown or duplicate functions",
        )


def files_for(log, tree):
    return {
        name: b64(log.content(item["hash"])) if item["kind"] == "file" else None
        for name, item in tree.items()
    }


def checked(correct, **details):
    return {"status": "passed" if correct else "failed", **details}


def replacement(log, record, case):
    """Compare the whole file after one permitted replacement against the accepted base."""
    name = case["path"]
    previous = log.snapshot(record["base"])["tree"].get(name)
    entry = record["tree"].get(name)
    require(
        previous
        and entry
        and previous["id"] == entry["id"]
        and previous["kind"] == entry["kind"] == "file",
        "Expected the same existing file",
    )
    old, new = case["before"].encode("utf-8"), case["after"].encode("utf-8")
    source = log.content(previous["hash"])
    require(source.count(old) == 1 and new not in source, "Ambiguous, absent or already applied update")
    expected = source.replace(old, new, 1)
    return checked(
        expected == log.content(entry["hash"]), base=previous["hash"], observed=entry["hash"]
    )


def _locations(record):
    result = {}
    for fn in record["functions"]:
        key = (fn["path"], fn.get("runtime_name", fn["name"]), fn.get("runtime_line", fn["line"]))
        require(key not in result, "Ambiguous runtime definition in the registry")
        result[key] = fn["fid"]
    return result


def _trace(answer, record):
    """Guest observations are supporting evidence, never authority for an expected outcome."""
    exact(answer, "value calls edges output")
    known = _locations(record)

    def identity(location):
        require(
            isinstance(location, list)
            and len(location) == 3
            and type(location[2]) is int
            and all(isinstance(x, str) for x in location[:2])
            and tuple(location) in known,
            "Runtime definition differs from the registry",
        )
        return known[tuple(location)]

    calls = sorted({identity(location) for location in answer["calls"]})
    edges = sorted({(identity(source), identity(target)) for source, target in answer["edges"]})
    return calls, [list(pair) for pair in edges]


def _step(runtime, files, record, params, **options):
    result = runtime.run(DRIVER, params, uid=60000, files=files, **options)
    require(result["returncode"] == 0, f"Case exited {result['returncode']}: {result['stderr'][-700:]}")
    require(len(result["stdout"]) <= 1024 * 1024, "Case response exceeds 1 MiB")
    answer = parse_json(result["stdout"])
    calls, edges = _trace(answer, record)
    return (
        answer["value"],
        {
            "observed_functions": calls,
            "observed_calls": edges,
            "output": answer["output"],
            "stderr": result["stderr"],
        },
        result["capture"],
    )


def preferences(runtime, files, record):
    details = {}
    durable = {}
    before = [True, True]
    calls, edges = set(), set()
    for name, command, status, expected, reject in STEPS:
        answer, trace, capture = _step(
            runtime,
            files,
            record,
            {"kind": "preferences", "command": command, "reject": reject},
            scratch={"data.json": b64(encode(durable).encode())},
            capture=("data.json",),
        )
        calls.update(trace["observed_functions"])
        edges.update(map(tuple, trace["observed_calls"]))
        durable = parse_json(base64.b64decode(capture["data.json"], validate=True))
        require(
            isinstance(durable, dict)
            and set(durable) <= {"A", "B"}
            and all(type(v) is bool for v in durable.values()),
            "Invalid stored preferences",
        )
        exact(answer, "before after status writes")
        writes = answer.pop("writes")
        counts = [0] if status in (None, "denied", "invalid") else [0, 1] if name == "repeat" else [1]
        after = [expected.get(server, True) for server in ("A", "B")]
        wanted = {"before": before, "after": after, "status": status, "storage": expected}
        actual = {**answer, "storage": durable}
        correct = encode(wanted) == encode(actual) and type(writes) is int and writes in counts
        details[name] = checked(
            correct,
            expected={**wanted, "allowed_writes": counts},
            observed={**actual, "writes": writes},
            **trace,
        )
        before = after
    return checked(
        all(row["status"] == "passed" for row in details.values()),
        steps=details,
        observed_functions=sorted(calls),
        observed_calls=sorted(edges),
    )


def _case(runtime, files, record, case):
    kind = case["kind"]
    if kind == "file":
        entry = record["tree"].get(case["path"])
        actual = "absent" if entry is None else entry.get("hash", "directory")
        return checked(actual == case["expect"], observed=actual, expected=case["expect"])
    if kind == "preferences":
        result = preferences(runtime, files, record)
    else:
        params = {
            key: value
            for key, value in case.items()
            if key not in {"expect", "tests", "covers", "count"}
        }
        observed, trace, _ = _step(runtime, files, record, params)
        if kind == "unittest":
            expected = {
                "passed": sorted(case["tests"]),
                "total": len(case["tests"]),
                "skipped": [],
                "expected_failure": [],
                "unexpected_success": [],
                "failed": [],
            }
        elif kind == "project":
            expected = {
                "exit": 0,
                "runs": [{"count": case["count"], "skipped": 0, "expected_failure": 0, "ok": True}],
            }
        else:
            expected = case["expect"]
        result = checked(
            encode(expected) == encode(observed), expected=expected, observed=observed, **trace
        )
    missing = set(case.get("covers", [])) - set(result["observed_functions"])
    if missing:
        result.update(status="failed", missing_calls=sorted(missing))
    return result


def coverage(log, record, policy):
    contracts = {fid: row["spec"] for fid, row in log.contracts(record["generation"]).items()}
    expected = policy["contracts"]
    mismatch = sorted(
        fid
        for fid in set(contracts) | set(expected)
        if fid not in contracts or expected.get(fid) != fingerprint(contracts[fid])
    )
    active = {fid: spec for fid, spec in contracts.items() if not spec["retired"]}
    required = set()
    test_dirs = set()
    checked_modules = set()
    checked_paths = set()
    for case in policy["cases"].values():
        if case["kind"] in {"file", "replacement"}:
            checked_paths.add(case["path"])
        if case["kind"] == "unittest":
            folder = case["directory"] + "/"
            test_dirs.add(folder)
            # A weak ordinary test cannot substitute for a product outcome.
            required.update(
                fid
                for fid in case["covers"]
                if fid in active
                and active[fid]["path"].startswith(folder)
                and PurePosixPath(active[fid]["path"]).name.startswith("test_")
            )
        elif case["kind"] == "project":
            required.update(
                fid
                for fid in case["covers"]
                if fid in active and active[fid]["path"] == "scripts/check.py"
            )
            checked_modules.add("scripts/check.py")
        elif case["kind"] == "module":
            # An imported value verifies only the named module, never a function body.
            checked_modules.add(case["module"])
        else:
            required.update(case.get("covers", []))
        if case["kind"] == "script":
            checked_modules.add(case["path"])
    missing = sorted(set(active) ^ required)
    affected = set()
    for op in record["operations"]:
        if op["operation"] not in {"import", "mkdir"}:
            affected.add(op["path"])
            if "destination" in op:
                affected.add(op["destination"])
    unchecked = sorted(name for name in affected - checked_paths if not name.lower().endswith(".py"))
    tests = []
    unanalyzed = []
    for name, entry in record["tree"].items():
        if entry["kind"] != "file" or not name.lower().endswith(".py"):
            continue
        leaf = PurePosixPath(name).name
        if leaf.startswith("test_") and not any(name.startswith(folder) for folder in test_dirs):
            tests.append(name)
        if (
            leaf != "__init__.py"
            and name not in checked_modules
            and not any(spec["path"] == name for spec in active.values())
            and log.content(entry["hash"]).strip()
        ):
            unanalyzed.append(name)
    return checked(
        not (mismatch or missing or tests or unanalyzed or unchecked),
        contract_mismatches=mismatch,
        missing_behavior=missing,
        missing_discovery=tests,
        missing_script_check=unanalyzed,
        unchecked_files=unchecked,
    )


class Verifier:
    def __init__(self, runtime):
        self.runtime = runtime

    def __call__(self, log, record):
        _, policy = log.assignment(record["task"])
        require(self.runtime.identity == policy["runtime"], "Verifier runtime changed")
        results = {"contract coverage": coverage(log, record, policy)}
        if results["contract coverage"]["status"] != "passed":
            for name in policy["cases"]:
                results[name] = {"status": "unavailable", "detail": "Resolve contract coverage first"}
            return results
        files = files_for(log, record["tree"])
        for name, case in sorted(policy["cases"].items()):
            try:
                results[name] = (
                    replacement(log, record, case)
                    if case["kind"] == "replacement"
                    else _case(self.runtime, files, record, case)
                )
            except Unavailable as error:
                results[name] = {"status": "unavailable", "detail": str(error)[:800]}
            except (Rejected, TypeError, ValueError, KeyError, RecursionError) as error:
                results[name] = {"status": "failed", "detail": str(error)[:800]}
        return results
