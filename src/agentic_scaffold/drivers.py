"""This string runs only in the unprivileged guest. It never receives expected outputs."""

DRIVER = r"""
import asyncio
from contextlib import redirect_stdout, redirect_stderr
from functools import cached_property
import importlib
import inspect
import io
import json
import os
from pathlib import Path
import runpy
import sys
import unittest

params = json.load(sys.stdin)
root = str(Path.cwd()) + "/"
sys.path[:0] = [root, root + "src"]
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

def load_module(path):
    file = Path(root) / path
    folder = file.parent
    parts = [] if file.name == "__init__.py" else [file.stem]
    while folder != Path(root) and (folder / "__init__.py").is_file():
        parts.insert(0, folder.name)
        folder = folder.parent
    if folder == file.parent:
        return runpy.run_path(str(file))
    if not all(part.isidentifier() for part in parts):
        raise ValueError("Expected Python package and module names")
    sys.path.insert(0, str(folder))
    module = importlib.import_module(".".join(parts))
    if not module.__file__ or Path(module.__file__).resolve() != file:
        raise ValueError("Imported module differs from the requested project file")
    return vars(module)

def module_value():
    namespace = load_module(params["module"])
    name = params["name"]
    if name not in namespace:
        raise ValueError(f"Module does not define {name}")
    value = namespace[name]
    if not json_value(value):
        raise ValueError(f"Module variable {name} is not JSON-compatible")
    return value

def read_property(instance, name):
    return getattr(instance, name)

def call():
    module = load_module(params["module"])
    names = params["name"].split(".")
    target = module[names[0]]
    args, kwargs = params["args"], params["kwargs"]
    for index, item in enumerate(names[1:], 1):
        if inspect.isclass(target):
            member = inspect.getattr_static(target, item)
            if isinstance(member, (property, cached_property)):
                instance = target()
                tail = names[index + 1:]
                if not tail:
                    if args or kwargs:
                        raise TypeError("A property getter does not accept arguments")
                    # Read through the descriptor inside the exception check.
                    target, args = read_property, [instance, item]
                    break
                if isinstance(member, property) and tail in (["setter"], ["deleter"]):
                    accessor = member.fset if tail == ["setter"] else member.fdel
                    if accessor is None:
                        raise ValueError("Missing property accessor")
                    target = accessor.__get__(instance, target)
                    break
                raise ValueError("Invalid property target")
            if not isinstance(member, (staticmethod, classmethod, type)):
                target = target()
        target = getattr(target, item)
    inspect.signature(target).bind(*args, **kwargs)
    try:
        result = target(*args, **kwargs)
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

    directory = Path(root) / params["directory"]
    missing = {file for file in directory.rglob("test_*.py") if file.is_file()}
    loader = unittest.TestLoader()
    suite = loader.discover(str(directory), pattern="test_*.py")
    if loader.errors:
        raise ValueError("\n".join(loader.errors))
    pending = [suite]
    while pending:
        case = pending.pop()
        if isinstance(case, unittest.TestSuite):
            pending.extend(case)
        else:
            file = getattr(sys.modules.get(type(case).__module__), "__file__", None)
            if file:
                missing.discard(Path(file).resolve())
    if missing:
        raise ValueError("No test cases discovered in " + ", ".join(
            sorted(str(file.relative_to(directory)) for file in missing)
        ) + ". Check nested __init__.py files and test definitions.")
    expected = suite.countTestCases()
    report = Result()
    suite.run(report)
    if not expected or report.testsRun != expected:
        raise ValueError("Incomplete unittest run")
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
        result = {"module": module_value, "call": call, "unittest": tests, "script": script, "project": project,
                  "preferences": preference}[params["kind"]]()
finally:
    sys.setprofile(None)
print(json.dumps({"value": result, "calls": sorted(seen), "edges": sorted(edges),
                  "output": console.getvalue()[-1500:]}, allow_nan=False, separators=(",", ":")))
"""
