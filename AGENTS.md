# Working in this project

- Start at the directory containing [scaffold.toml](scaffold.toml). Read the assignment, [requirements](docs/requirements.md) and [architecture](docs/architecture.md). Use the manager's handoff for managed work or the [task record](docs/tasks/README.md) otherwise.
- Confirm the base revision, role, allowed paths and required evidence. Search for existing behavior and reproduce the request before editing. If every case already passes, report the evidence without changing the program. Record missing evidence as unknown.
- For managed work, use the owner-issued session and manager for every file operation. If enforcement is unavailable, inspect and report only. Request a scope or contract change when needed. Leave the manager, private checks, history and Git administration to their owners.
- Run `python3 -I -B scripts/check.py` from the root for ordinary checks on trusted code. Use the assigned isolated runner for untrusted changes. An ordinary test pass does not authorize acceptance or release.
- Hand off the exact revision, commands, outcomes, unresolved failures, next step and recovery point. Keep private evidence outside the checkout.
