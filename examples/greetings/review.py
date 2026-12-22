"""A fresh worker reproduces the failed write from a selected candidate."""

import json
import sys

view = json.load(sys.stdin)
sys.path.insert(0, "/project")
import greetings

revision = view["view_revision"]
proposal = next((p for p in view["proposals"] if p["revision"] == revision), None)
store = {}
reply = greetings.set_enabled(store, "A", "admin", False)
value = greetings.enabled(dict(store), "A")
message = f"Revision {revision} returned {reply} for disabling A. On reload, A was {value}."
if proposal:
    failures = [s for run in proposal["checks"] for case in run.values() for s in case["failed_steps"]]
    message += f" The recorded failures were {', '.join(failures)}."
message += f" I found {len(view['contracts'])} contracts and {len(view['inventory'])} paths."
print(json.dumps({"action": "report", "purpose": message}))
