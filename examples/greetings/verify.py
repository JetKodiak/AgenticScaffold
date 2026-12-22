"""Ask the protected verifier for an independent check or an explicit decision."""

import json
import sys

view = json.load(sys.stdin)
selected = view["view_revision"]
proposal = next((p for p in view["proposals"] if p["revision"] == selected), None)
if proposal and not proposal["stale"] and view["intent"] in ("check", "accept"):
    response = {
        "action": view["intent"],
        "revision": selected,
        "purpose": "Require the protected outcomes on this exact revision.",
    }
else:
    response = {"action": "report", "purpose": "Select a current proposal to verify."}
print(json.dumps(response))
