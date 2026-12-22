"""Owner-controlled fixture clients. A fresh restricted child gets one private pipe."""

import tempfile
from pathlib import Path

from .isolation import launch
from .model import Rejected, require


CLIENT = r"""
import base64
import json
from pathlib import Path
import sys
data = json.load(sys.stdin)
view = Path(data["view"])
request = data["request"]
# Read-only inventory search and isolated scratch. Only the proposal crosses
# the pipe. The worker never receives a writer handle or private record path.
inspected = sorted(str(p.relative_to(view)) for p in view.rglob("*"))
for change in request.get("operations", []):
    if change["operation"] in {"create", "mkdir"}:
        change["examined"] = inspected
    if "content" in change:
        proposed = Path("proposed")
        proposed.write_bytes(base64.b64decode(change["content"], validate=True))
        change["content"] = base64.b64encode(proposed.read_bytes()).decode("ascii")
print(json.dumps(request))
"""

HANDOFF = r"""
import json
from pathlib import Path
import sys

data = json.load(sys.stdin)
work = data["handoff"]
if sorted(work["inventory"]) != sorted(str(p.relative_to(data["view"])) for p in Path(data["view"]).rglob("*")):
    raise SystemExit("View differs from handoff")
unfinished = [item["revision"] for item in work["pending"] if item["failures"]]
print(json.dumps({"accepted": work["accepted"], "reproduce": unfinished[-1] if unfinished else None,
                  "contract_ids": sorted(work["contracts"]), "next": work["next"]}))
"""


class BoundClient:
    """Only the writer creates a binding. Never deserialize a binding from a request."""

    def __init__(self, writer, principal):
        writer.task.role(principal)
        self.writer = writer
        self.principal = principal

    def send(self, request):
        view = self.writer.publication.worktree(self.writer.log.get("exported"))
        with tempfile.TemporaryDirectory(prefix="scaffold-session-") as tmp:
            message = launch(view, Path(tmp), CLIENT, {"view": str(view), "request": request})
        return self.writer.request(self.principal, message)

    def handoff(self):
        """Send only public task data and findings, never protected test inputs."""
        state = self.writer.status()
        require(not state["issues"], "Reconcile the checkout before handing off")
        packet = {key: state[key] for key in ("accepted", "inventory", "functions", "contracts", "next")}
        packet["task"] = self.writer.task.task
        packet["request"] = self.writer.task.request
        packet["scope"] = self.writer.task.editable
        packet["role"] = self.writer.task.role(self.principal)
        packet["pending"] = [
            {
                "revision": item["revision"],
                "base": item["base"],
                "issues": item["issues"],
                "failures": [
                    case
                    for run in item["checks"]
                    for case, finding in run.items()
                    if finding["status"] != "passed"
                ],
            }
            for item in state["proposals"]
            if not item["stale"]
        ]
        view = self.writer.publication.worktree(state["exported"])
        with tempfile.TemporaryDirectory(prefix="scaffold-resume-") as tmp:
            return launch(view, Path(tmp), HANDOFF, {"view": str(view), "handoff": packet})


def expect_denial(client, request, reason):
    try:
        client.send(request)
    except Rejected as exc:
        require(reason in str(exc), f"Wrong reason for rejection: {exc}")
        return str(exc)
    raise RuntimeError("Expected a denial, but the request succeeded")
