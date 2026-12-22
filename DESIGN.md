# Design and limitations

## Who can change a project

The owner runs the manager, chooses the release, reviews the assignment and enrolls distinct Python programs. The manager keeps their exact bytes in a private content store. The [enrollment code](src/agentic_scaffold/enrollment.py) records each program's digest, role and guest user number. The owner can replace a worker only through a fresh assignment. Changing one of the original program files does not alter a stored program.

The [launcher](worker/Host.swift) boots a new Linux VM for each program or executable test. The guest has one virtual CPU, 512 MiB of RAM, an entropy device and an output console. It has no host mounts, persistent disk, network adapter or interactive terminal. The boot image includes a private job file. The [controller](worker/controller.py) installs regular project files and directories as read-only, gives the assigned user a writable scratch directory and starts Python without supplementary groups. It limits processes, file size, CPU time and address space. It accepts one response, captures only requested scratch files and shuts down the VM.

The [owner process](src/agentic_scaffold/managed.py) holds the private end of each launch. It checks the enrolled runtime hashes before launch and validates the response envelope and checksum. The worker cannot choose another program, submit results, supply the session's authority or issue an owner command. A historical `run` view permits only a report. An ordinary worker receives its assignment, current state, selected differences and open findings through stdin.

For [local coding](LOCAL_AGENT.md), the owner also trusts the host's Ollama server. The client sends a single file assignment to loopback after checking the enrolled tag and digest. The guest adapter sees the proposed reply and path list only. The owner compares the returned operation with the original reply before sending it to the writer. The model has no tools. A valid reply still needs the current assignment, accepted base and contract generation. A repair creates a new proposal against that base and leaves the failed revision intact.

The journal records the session, program and runtime, model tag and digest, server version, action, destination and fingerprints of the model request and response. The program does not store a separate chat transcript. Its proposals, reports and owner evidence can still contain sensitive data. A model digest identifies the build reported by a trusted server. It cannot establish who controls a session or prove the server's behavior.

The owner account, manager package, macOS, virtualization framework, Linux image, guest controller and installation process are trusted. Do not give the owner command or host shell to a worker. Root access on either system, a compromised owner account, malicious runtime replacement before enrollment, collusion between nominally distinct authors and VM escapes are outside the demonstrated controls. This release does not authenticate a human or an external AI service. A process launched directly on the Mac remains outside these restrictions.

## File and contract records

A private SQLite [journal](src/agentic_scaffold/journal.py) holds the project ID, assignments, content-addressed objects, observed import, proposals, decisions, evidence and exported Git heads. Triggers reject updates and deletes on historical tables. Current pointers can change through the writer. SHA-256 checks detect inconsistent records and file contents. An administrator able to rewrite the entire database is trusted.

The manager starts with an empty accepted revision. It records an incoming tree as an observation with unknown purposes and unverified function records. It reads regular files by directory descriptor and checks their fingerprints twice. It excludes root Git data and tool caches, reports exclusions and refuses unsafe entries and known private filename patterns. It cannot identify every secret. Review the source before import. It copies bytes and directories. It does not preserve original Git history, executable bits, extended attributes or links.

The [writer](src/agentic_scaffold/service.py) compares the current task, base revision and contract generation in a write transaction. It checks every [operation](src/agentic_scaffold/changes.py) against exact paths and permitted operations. It preserves old versions and records each actor, purpose, task and time. It stores the proposed tree and new observations before asking for a decision. An invalid operation rolls back the batch. A candidate with an unsupported definition or incomplete contract remains available for inspection.

The [Python analyzer](src/agentic_scaffold/tracking.py) inspects UTF-8 source without importing it. It records module path, qualified name, line span, normalized signature, implementation hash, file identity, authorship, imports, inferred local callers and unresolved calls. It links an explicitly named function to its designer's contract. A changed function does not rewrite that contract. Explicit moves keep the ID. An extraction receives another ID linked to its origin.

For a [supported decorator](MANAGED.md#decorated-functions-and-packages), the analyzer records the expressions in source order. It keeps the definition line for review and the first decorator line for Python runtime matching. A property getter and its setter can share a Python qualified name. The verifier distinguishes them by code location and requires a separate contract and coverage for each. A decorator name alone cannot prove what a runtime object does. A wrapper that returns the expected answer without entering a required function leaves that function uncovered.

An unknown function decorator, a mismatch with a pinned decorator list, an ambiguous definition, a generic definition, an anonymous function, certain dynamic calls, an incompatible encoding or a known unsupported source format prevents acceptance. The writer also rejects a conflicting signature, missing active implementation, retirement error or missing design.

Static analysis cannot identify every callable constructed at runtime, every language inside a data file or every possible import and caller. The guest records observed Python calls and caller pairs for the cases that ran. The verifier compares locations with the registry. Unresolved static calls remain visible even when tests pass. A matching return value on a finite set of inputs cannot establish arbitrary type constraints, side effects or correctness for every input. Candidate code shares a guest interpreter with its observation driver. A hostile candidate might interfere with local instrumentation. The owner must use independent outcomes and review unexpected behavior.

## Checks and decisions

The policy pins the expected contracts and named cases before a proposal. The [verifier](src/agentic_scaffold/verification.py) compares expected and observed outcomes on the Mac. It sends inputs to the VM without the expected answers. Only the preference protocol passes selected scratch bytes between boots. The host checks those bytes independently. Ordinary test success cannot replace required product outcomes. Changed contracts and new assignments invalidate earlier checks. The manager rechecks the whole project because inferred caller lists can be incomplete.

A verification attempt commits before running tests. The database lock is free while the guest runs. A concurrent winner can advance the project. When the first worker returns the manager saves its evidence and checks the original task, base, generation and proposal fingerprint again. Stale evidence cannot approve a newer revision. An interrupted, failed, missing or unavailable attempt prevents acceptance of that proposal. A new proposal needs its own evidence.

The acceptance transaction checks identity, scope, operation history, registry, exact candidate and recorded receipts. It commits the selected evidence and accepted pointer together. [Publication](src/agentic_scaffold/publication.py) then creates a separate versioned working copy and advances the private bare Git repository by comparing the expected old reference. It records synchronization only after comparing bytes and Git. The commit time comes from the stored revision so recovery can rebuild the same commit. Git contains project bytes and revision numbers. Private task data remains in the journal.

## Inspection and recovery

The [audit](src/agentic_scaffold/reconcile.py) rechecks assignment fingerprints, object hashes, file identities, transitions, observed functions, evidence, accepted ancestry and exports. A full audit includes historical exports and Git integrity. The journal retains unexplained findings when a later audit confirms reconciliation. Recovery preserves interrupted staging. A fresh restore reconstructs the authoritative exports. Keep an independent copy of the original location to preserve unrelated host changes.

The original host inspection commands store observations only. They cannot prevent edits. The legacy `proof` and `exercise` commands use small, same-account macOS sandbox fixtures. Their results apply only to those demonstrations. A failed VM launch never falls back to this code path.

## Current limits

| Item | Bound |
| --- | --- |
| Active project | 2,048 paths and 32 MiB of file data |
| Individual Python module | 2,000,000 bytes for static inspection |
| Change request | Up to 100 operations. The combined guest response must fit below 32 MiB, including base64 and JSON overhead. |
| Designer batch | 500 distinct contracts |
| Assignment | 3 to 32 workers, up to 100 named cases, 2,048 contract fingerprints |
| Worker program and extra input | 512 KiB of code and 1 MiB of optional JSON |
| Local coding session | One Python file, 8 KiB per source, 12 KiB encoded assignment, 1 MiB server response |
| Complete VM request | 72 MiB after JSON encoding, including the handoff and base64 files |
| Guest process | 12 CPU seconds, 18 wall seconds and 256 MiB address space. The launcher allows 25 seconds per boot. |
| File recovery | Every exported revision occupies a separate full copy. The database deduplicates identical objects. |

These are prototype limits. Large histories can exhaust the message budget before a project reaches the file limit. Keep the exact installation with its backup. For larger projects, measure storage and revise the limits and handoff protocol in a reviewed release first.
