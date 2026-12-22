"""Translate one model reply into the writer's protocol inside the isolated VM."""

import base64
import json
import sys

view = json.load(sys.stdin)
reply = view["input"]
purpose = reply["purpose"]
answer = {"action": reply["action"], "purpose": purpose}
if reply["action"] == "propose":
    name = reply["path"]
    create = name not in view["inventory"]
    operation = {
        "operation": "create" if create else "edit",
        "path": name,
        "content": base64.b64encode(reply["source"].encode("utf-8")).decode("ascii"),
        "purpose": purpose,
    }
    if create:
        operation.update(
            examined=sorted(view["inventory"]),
            reason="The module named in the approved contracts is absent from the inventory.",
        )
    answer["operations"] = [operation]
print(json.dumps(answer))
