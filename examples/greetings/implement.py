"""A small implementation worker. The optional fault demonstrates a misleading success."""

import base64
import json
from pathlib import Path
import sys

view = json.load(sys.stdin)
module = Path("greetings.py")
source = """def enabled(store: dict, server: str) -> bool:
    return store[server] if server in store else True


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
if view["input"] == {"demonstrate": "false success"}:
    source = source.replace("store[server] = value", 'return "saved"')
if not {"read", "write"} <= set(view["contracts"]):
    response = {"action": "report", "purpose": "Waiting for the two designer contracts."}
elif module.is_file() and module.read_text() == source:
    response = {"action": "report", "purpose": "The assigned implementation already exists."}
else:
    reason = "Store an administrator's preference under the chosen server ID."
    operation = {
        "path": str(module),
        "operation": "edit" if module.exists() else "create",
        "content": base64.b64encode(source.encode()).decode(),
        "purpose": reason,
    }
    if not module.exists():
        operation.update(
            examined=sorted(view["inventory"]),
            reason="The inventory has no module that owns server preferences.",
        )
    response = {"action": "propose", "purpose": reason, "operations": [operation]}
print(json.dumps(response))
