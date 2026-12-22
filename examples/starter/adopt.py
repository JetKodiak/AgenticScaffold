"""Adopt reviewed paths without proposing any source changes."""

import json
import sys

purposes = {
    ".github": "Hold GitHub repository configuration.",
    ".github/workflows": "Keep continuous integration workflows together.",
    ".github/workflows/check.yml": "Run the ordinary check in the supported Python matrix.",
    ".gitignore": "Exclude local files and disposable output.",
    "AGENTS.md": "Give incoming agents the project workflow.",
    "README.md": "Explain setup, ordinary checks and recovery.",
    "docs": "Keep project requirements and design decisions with the starter.",
    "docs/architecture.md": "Describe how the command, tests and manager interact.",
    "docs/decisions": "Preserve consequential project choices.",
    "docs/decisions/0001-acceptance.md": "Keep acceptance authority outside the checkout.",
    "docs/requirements.md": "Define REQ-001 and REQ-002.",
    "docs/tasks": "Locate assignments and public task records.",
    "docs/tasks/README.md": "Explain the practice assignment and handoff fields.",
    "scaffold.toml": "Record the starter version, layout and Python conventions.",
    "scripts": "Hold the ordinary check command.",
    "scripts/check.py": "Validate layout, documentation and the test run.",
    "src": "Hold the replaceable starter program.",
    "src/preflight.py": "Summarize the results supplied to the example command.",
    "tests": "Hold ordinary regression tests.",
    "tests/test_preflight.py": "Check example output, exit status and lack of edits.",
}
view = json.load(sys.stdin)
for name, purpose in (view["input"] or {}).items():
    if name not in purposes:
        purposes[name] = purpose
missing = set(view["inventory"]) - set(purposes)
if not view["unreviewed_import"]:
    response = {"action": "report", "purpose": "No pending import. Leave the starter unchanged."}
elif missing or view["tracking"]:
    response = {
        "action": "report",
        "purpose": "Resolve tracking or missing purposes first. " + ", ".join(sorted(missing))[:1500],
    }
else:
    response = {
        "action": "propose",
        "operations": [],
        "adopt": {name: purposes[name] for name in view["inventory"]},
        "purpose": "Review the existing starter as supplied, without edits.",
    }
print(json.dumps(response))
