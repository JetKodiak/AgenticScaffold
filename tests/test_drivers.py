"""Exercise the guest protocol locally with authored, disposable fixtures only."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from agentic_scaffold.drivers import DRIVER
from agentic_scaffold.model import Rejected, fingerprint
from agentic_scaffold.tracking import observe
from agentic_scaffold.verification import _case, _trace, coverage, validate_cases


class DriverTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.functions = []

    def module(self, path, code):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code)
        definitions, errors = observe(path, code.encode())
        self.assertEqual(errors, [])
        self.functions.extend(dict(item, fid=item["name"]) for item in definitions)
        return definitions

    def execute(self, params, error=None):
        child = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", DRIVER],
            cwd=self.root, text=True, input=json.dumps(params), capture_output=True, timeout=15,
        )
        if error:
            self.assertNotEqual(child.returncode, 0)
            self.assertIn(error, child.stderr)
            return
        self.assertEqual(child.returncode, 0, child.stderr)
        answer = json.loads(child.stdout)
        calls, edges = _trace(answer, {"functions": self.functions})
        return answer["value"], calls, edges

    def call(self, module, name, *args, error=None):
        return self.execute({"kind": "call", "module": module, "name": name,
                             "args": args, "kwargs": {}}, error)

    def test_package_data_requires_an_independent_import_check(self):
        settings = "src/ratings/settings.py"
        service = "src/ratings/service.py"
        self.module("src/ratings/__init__.py", "BASE = 3\n")
        self.module(settings, "from . import BASE\nRATE = 2 * BASE\n")
        self.module(service, "from .settings import RATE\ndef rate(): return RATE\n")
        spec = {"path": service, "retired": False}
        log = SimpleNamespace(contracts=lambda generation: {"rate": {"spec": spec}},
                              content=lambda path: (self.root / path).read_bytes())
        tree = {path: {"kind": "file", "hash": path} for path in (settings, service)}
        record = {"tree": tree, "functions": self.functions, "generation": 1, "operations": []}
        call = {"kind": "call", "module": service, "name": "rate", "args": [],
                "kwargs": {}, "covers": ["rate"], "expect": {"return": 6}}
        case = {"kind": "module", "module": settings, "name": "RATE", "expect": 6}
        policy = {"contracts": {"rate": fingerprint(spec)}, "cases": {"service": call}}
        self.assertEqual(coverage(log, record, policy)["missing_script_check"], [settings])
        policy["cases"]["settings"] = case
        validate_cases(policy["contracts"], policy["cases"])
        self.assertEqual(coverage(log, record, policy)["status"], "passed")
        for invalid in (dict(case, covers=["rate"]), dict(case, name="RATE.value"),
                        dict(case, module="../hidden.py"), dict(case, module="file.txt")):
            with self.assertRaises(Rejected):
                validate_cases(policy["contracts"], {"bad": invalid})

        def run(program, params, **options):
            self.assertNotIn("expect", params)
            child = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", program],
                                   cwd=self.root, input=json.dumps(params), text=True,
                                   capture_output=True, timeout=15)
            return dict(returncode=child.returncode, stdout=child.stdout, stderr=child.stderr,
                        capture={})

        runtime = SimpleNamespace(run=run)
        self.assertEqual(_case(runtime, {}, record, call)["status"], "passed")
        self.assertEqual(_case(runtime, {}, record, case)["observed"], 6)
        self.assertEqual(_case(runtime, {}, record, case)["status"], "passed")
        self.module(settings, "RATE = 9\n")
        self.assertEqual(_case(runtime, {}, record, case)["status"], "failed")
        self.module(settings, "RATE = True\n")
        self.assertEqual(_case(runtime, {}, record, dict(case, expect=1))["status"], "failed")
        self.module(settings, "RATE = {'x': [1, None, True]}\n")
        nested = dict(case, expect={"x": [1, None, True]})
        self.assertEqual(_case(runtime, {}, record, nested)["status"], "passed")
        self.module(settings, "RATE = {1, 2}\n")
        with self.assertRaisesRegex(Rejected, "JSON-compatible"):
            _case(runtime, {}, record, case)
        self.module(settings, "from .missing import RATE\n")
        with self.assertRaisesRegex(Rejected, "ModuleNotFoundError"):
            _case(runtime, {}, record, case)
        self.module(settings, "OTHER = 1\n")
        with self.assertRaisesRegex(Rejected, "RATE"):
            _case(runtime, {}, record, case)
        policy["cases"].pop("service")
        self.assertEqual(coverage(log, record, policy)["missing_behavior"], ["rate"])

    def test_property_access_and_exact_lines(self):
        path = "options.py"
        defs = self.module(path, """class Options:
    @property
    def size(self):
        return 12

    @size.setter
    def size(self, value):
        if value < 0:
            raise ValueError("negative")

    @size.deleter
    def size(self):
        raise PermissionError()

    @property
    def unavailable(self):
        raise LookupError()
""")
        self.assertEqual([d["name"] for d in defs],
                         ["Options.size", "Options.size.setter", "Options.size.deleter", "Options.unavailable"])
        self.assertEqual((defs[0]["line"], defs[0]["runtime_line"]), (3, 2))
        self.assertEqual(defs[1]["decorators"], ["size.setter"])
        for name, args, expected in (
            ("size", [], {"return": 12}), ("size.setter", [2], {"return": None}),
            ("size.setter", [-1], {"raises": "ValueError"}),
            ("size.deleter", [], {"raises": "PermissionError"}),
            ("unavailable", [], {"raises": "LookupError"}),
        ):
            with self.subTest(name=name, args=args):
                qualified = "Options." + name
                self.assertEqual(self.call(path, qualified, *args)[:2], (expected, [qualified]))
        self.call(path, "Options.size", 1, error="does not accept arguments")
        with self.assertRaisesRegex(Rejected, "Runtime definition"):
            _trace({"value": {}, "calls": [[path, "Options.size", 3]], "edges": [], "output": ""},
                   {"functions": self.functions})

    def test_package_calls_and_method_binding(self):
        self.module("src/values/__init__.py", "from .numbers import BASE\n")
        self.module("src/values/numbers.py", "BASE = 7\n")
        path = "src/values/service.py"
        self.module(path, """from . import BASE
from functools import cached_property, lru_cache

class Factory:
    def __init__(self, required):
        raise RuntimeError("do not construct")

    @staticmethod
    @lru_cache(maxsize=4)
    def scale(value):
        return value * BASE

    @classmethod
    async def label(cls):
        return cls.__name__

class Unit:
    @cached_property
    def default(self):
        return Factory.scale(1)
""")
        self.assertEqual(self.call(path, "Factory.scale", 2)[:2], ({"return": 14}, ["Factory.scale"]))
        self.assertEqual(self.call(path, "Factory.label")[:2], ({"return": "Factory"}, ["Factory.label"]))
        actual, calls, edges = self.call(path, "Unit.default")
        self.assertEqual(actual, {"return": 7})
        self.assertEqual(calls, ["Factory.scale", "Unit.default"])
        self.assertEqual(edges, [["Unit.default", "Factory.scale"]])

    def test_async_command_callback_on_an_offline_fixture(self):
        path = "commands.py"
        self.module(path, """class Bot:
    def command(self, name):
        def register(callback):
            self.callback = callback
            return self
        return register

bot = Bot()

@bot.command(name="ping")
async def ping(value):
    return value + 1
""")
        value, calls, _ = self.call(path, "ping.callback", 10)
        self.assertEqual(value, {"return": 11})
        self.assertEqual(calls, ["Bot.command", "Bot.command.register", "ping"])

    def test_incomplete_discovery_fails_even_when_named_test_passes(self):
        self.module("tests/test_first.py", """import unittest
class T(unittest.TestCase):
    def test_first(self): pass
""")
        self.module("tests/nested/test_second.py", """import unittest
class T(unittest.TestCase):
    def test_second(self): self.fail("found")
""")
        params = {"kind": "unittest", "directory": "tests"}
        self.execute(params, error="nested/test_second.py")
        self.module("tests/nested/__init__.py", "")
        value, _, _ = self.execute(params)
        self.assertEqual(value["total"], 2)
        self.assertIn("found", str(value["failed"]))

    def test_unsupported_or_unmatched_decorators_still_block(self):
        for decorator in ("unknown", "property()", "size.setter", "bot.command(name=dynamic())",
                          "other.command()", "bot.command(**options)", "cache(make())"):
            with self.subTest(decorator=decorator):
                source = f"class Config:\n    @{decorator}\n    def size(self): pass\n"
                self.assertTrue(observe("options.py", source.encode())[1])
        for decorator in ("bot.event", "commands.command()", "app_commands.command(name='hello')",
                          "bot.tree.command()", "commands.Cog.listener()", "functools.cache"):
            with self.subTest(decorator=decorator):
                source = f"@{decorator}\nasync def ping(value): pass\n"
                defs, errors = observe("commands.py", source.encode())
                self.assertFalse(errors)
                self.assertIn("decorators", defs[0])
