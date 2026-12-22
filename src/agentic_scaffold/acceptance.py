"""Protected outcome checks for the isolated Python preference exercise.

The controller never imports candidate code. A fresh worker reconstructs
storage from the preceding write for each step. Expected outcomes live here,
outside its readable view.
"""

import json
from pathlib import Path
import stat
import tempfile

from .isolation import launch
from .model import require
from .publication import compare, materialize


CASES = (
    "default",
    "disable",
    "repeat",
    "denied",
    "invalid",
    "rejected_write",
    "enable",
    "reload",
    "other_server",
    "final_reload",
)

STEPS = [
    ("default", None, None, {}, False),
    ("disable", ["A", "admin", False], "saved", {"A": False}, False),
    ("repeat", ["A", "admin", False], "saved", {"A": False}, False),
    ("denied", ["A", "member", True], "denied", {"A": False}, False),
    ("invalid", ["A", "admin", 1], "invalid", {"A": False}, False),
    ("rejected_write", ["A", "admin", True], "failed", {"A": False}, True),
    ("enable", ["A", "admin", True], "saved", {"A": True}, False),
    ("reload", None, None, {"A": True}, False),
    ("other_server", ["B", "admin", False], "saved", {"A": True, "B": False}, False),
    ("final_reload", None, None, {"A": True, "B": False}, False),
]

# No expected values go into this driver. It lives in an isolated process.
DRIVER = r"""
import json
from pathlib import Path
import sys

params = json.load(sys.stdin)
sys.path.insert(0, params["view"])
import greetings

class Storage(dict):
    writes = 0

    def __setitem__(self, key, value):
        self.writes += 1
        if params["reject"]:
            raise OSError("Synthetic rejected write")
        super().__setitem__(key, value)
        Path("data.json").write_text(json.dumps(self), encoding="utf-8")

store = Storage(json.loads(Path("data.json").read_text(encoding="utf-8")))
def read():
    return [greetings.enabled(store, name) for name in ("A", "B")]

before = read()
status = greetings.set_enabled(store, *params["command"]) if params["command"] else None
print(json.dumps({"before": before, "after": read(), "status": status, "writes": store.writes}))
"""


def _read_storage(root):
    file = root / "data.json"
    info = file.lstat()
    require(
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 4096,
        "Unexpected storage output",
    )
    result = json.loads(file.read_bytes())
    require(
        isinstance(result, dict)
        and set(result) <= {"A", "B"}
        and all(type(v) is bool for v in result.values()),
        "Unexpected stored setting",
    )
    return result


def verify_greetings(journal, record):
    """The trusted process checks observed values and persisted bytes independently."""
    results = {}
    with tempfile.TemporaryDirectory(prefix="preference-test-") as tmp:
        directory = Path(tmp).resolve()
        view = directory / "view"
        materialize(journal, record["tree"], view)
        expected_before = [True, True]
        durable = {}
        for name, command, expected_status, expected_store, reject in STEPS:
            with tempfile.TemporaryDirectory(dir=directory, prefix="worker-") as scratch:
                root = Path(scratch)
                (root / "data.json").write_text(json.dumps(durable), encoding="utf-8")
                answer = launch(
                    view,
                    root,
                    DRIVER,
                    {
                        "view": str(view),
                        "command": command,
                        "reject": reject,
                    },
                )
                durable = _read_storage(root)
            expected_after = [expected_store.get(server, True) for server in ("A", "B")]
            writes = answer.get("writes")
            correct_writes = type(writes) is int and (
                writes == 0
                if expected_status in (None, "denied", "invalid")
                else writes in (0, 1)
                if name == "repeat"
                else writes == 1
            )
            success = (
                answer.get("status") == expected_status
                and correct_writes
                and durable == expected_store
                and answer.get("before") == expected_before
                and answer.get("after") == expected_after
                and all(type(v) is bool for v in answer["before"] + answer["after"])
            )
            results[name] = {
                "status": "passed" if success else "failed",
                "expected": {
                    "response": expected_status,
                    "before": expected_before,
                    "after": expected_after,
                    "storage": expected_store,
                },
                "observed": {**answer, "storage": durable},
            }
            expected_before = expected_after
        require(not compare(view, record["tree"]), "Candidate changed during verification")
    return results
