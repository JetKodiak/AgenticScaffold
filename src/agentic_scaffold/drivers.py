"""This string runs only in the unprivileged guest. It never receives expected outputs."""

DRIVER = r"""
import asyncio
from contextlib import redirect_stdout, redirect_stderr
import inspect
import io
import json
import os
from pathlib import Path
import runpy
import sys
import unittest

params = json.load(sys.stdin)
root = "/project/"
sys.path[:0] = ["/project", "/project/src"]
seen = set()
edges = set()

def location(frame):
    code = frame.f_code
    name = code.co_qualname.replace(".<locals>.", ".")
    # Module and class bodies are code objects too, but are not function calls.
    if code.co_flags & inspect.CO_NEWLOCALS and code.co_filename.startswith(root) and "<" not in name:
        return (code.co_filename[len(root):], name, code.co_firstlineno)

def observe(frame, event, arg):
    if event != "call":
        return
    called = location(frame)
    if called:
        seen.add(called)
        caller = location(frame.f_back) if frame.f_back else None
        if caller:
            edges.add((caller, called))
        if len(seen) + len(edges) > 12000:
            raise RuntimeError("Observation limit exceeded")

def json_value(value):
    if type(value) in (str, int, float, bool, type(None)):
        return True
    if type(value) is list:
        return all(json_value(item) for item in value)
    if type(value) is dict:
        return all(type(key) is str and json_value(item) for key, item in value.items())
    return False

def call():
    module = runpy.run_path(root + params["module"])
    names = params["name"].split(".")
    target = module[names[0]]
    for item in names[1:]:
        if inspect.isclass(target):
            target = target()
        target = getattr(target, item)
    inspect.signature(target).bind(*params["args"], **params["kwargs"])
    try:
        result = target(*params["args"], **params["kwargs"])
        if inspect.isawaitable(result):
            result = asyncio.run(result)
    except Exception as exc:
        return {"raises": type(exc).__name__}
    if not json_value(result):
        raise ValueError("Expected a JSON-compatible result with string object keys")
    return {"return": result}

def script():
    sys.argv = [root + params["path"], *params["args"]]
    status = 0
    with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
        try:
            runpy.run_path(sys.argv[0], run_name="__main__")
        except SystemExit as exc:
            status = exc.code if exc.code is not None else 0
    return {"stdout": output.getvalue(), "stderr": errors.getvalue(), "exit": status}

def tests():
    class Result(unittest.TestResult):
        def __init__(self):
            super().__init__()
            self.passed = []

        def addSuccess(self, test):
            super().addSuccess(test)
            self.passed.append(test.id())

    suite = unittest.defaultTestLoader.discover(root + params["directory"], pattern="test_*.py")
    report = Result()
    suite.run(report)
    return {"passed": sorted(report.passed), "total": report.testsRun,
            "skipped": [test.id() for test, _ in report.skipped],
            "unexpected_success": [test.id() for test in report.unexpectedSuccesses],
            "expected_failure": [test.id() for test, _ in report.expectedFailures],
            "failed": [[test.id(), reason[-1500:]]
                       for test, reason in report.failures + report.errors]}

def project():
    # The starter's ordinary check also validates links, layout and source files.
    runs = []
    runner = unittest.TextTestRunner.run
    def counted(self, suite):
        result = runner(self, suite)
        runs.append({"count": result.testsRun, "skipped": len(result.skipped),
                     "expected_failure": len(result.expectedFailures), "ok": result.wasSuccessful()})
        return result
    unittest.TextTestRunner.run = counted
    sys.argv = [root + "scripts/check.py"]
    status = 0
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as exc:
        status = exc.code if exc.code is not None else 0
    return {"exit": status, "runs": runs}

def preference():
    import greetings
    file = Path("/scratch/data.json")

    class Storage(dict):
        writes = 0
        def __setitem__(self, key, value):
            self.writes += 1
            if params["reject"]:
                raise OSError("Storage rejected the write")
            super().__setitem__(key, value)
            file.write_text(json.dumps(self), encoding="utf-8")

    store = Storage(json.loads(file.read_bytes()))
    def read():
        return [greetings.enabled(store, name) for name in ("A", "B")]
    before = read()
    status = greetings.set_enabled(store, *params["command"]) if params["command"] else None
    return {"before": before, "after": read(), "status": status, "writes": store.writes}

sys.setprofile(observe)
try:
    with redirect_stdout(io.StringIO()) as console:
        result = {"call": call, "unittest": tests, "script": script, "project": project,
                  "preferences": preference}[params["kind"]]()
finally:
    sys.setprofile(None)
print(json.dumps({"value": result, "calls": sorted(seen), "edges": sorted(edges),
                  "output": console.getvalue()[-1500:]}, allow_nan=False, separators=(",", ":")))
"""
