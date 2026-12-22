"""An example designer. The manager versions every submitted specification."""

import json
import sys

view = json.load(sys.stdin)
specs = {
    "read": {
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
    },
    "write": {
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
    },
}
changes = [
    {"fid": name, "spec": spec}
    for name, spec in specs.items()
    if view["contracts"].get(name, {}).get("spec") != spec
]
if changes:
    response = {
        "action": "contracts",
        "entries": changes,
        "purpose": "Specify the two preference functions before implementing them.",
    }
else:
    response = {"action": "report", "purpose": "Both preference contracts match the assignment."}
print(json.dumps(response))
