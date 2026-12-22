# Implementation plan and remaining work

The [first reliability review](#reliability-work) covered manager 0.2.1. The [second review](#second-review) covers 0.3.0 and its first local coding assignment. See the [verification record](VERIFICATION.md) for the scope of the tests and the [remaining roadmap](#remaining-roadmap) for open work.

December 22, 2026. Starting point is the local AgenticScaffold 0.1.0 template and its separately installed manager. The December 7 Project Manager Requirements Guide supplies the ten required scenarios. The December 22 implementation plan sets their order and keeps the writer outside the template.

The original demonstrations used fixed requests and same-account clients. A real checkout has only inspection commands. Preserve the original installation for rollback.

## 1. Establish a separate execution environment

Use the Mac's virtualization support to launch a disposable Linux worker with its own resources. Give it a read-only copy of the assigned files, private writable space and one message channel. Keep the host project, registry, Git data, policy, installation and private verifier outside the guest. Do not attach host directories, network interfaces or credentials. Limit memory, wall time and response size.

Bind the worker to an owner-enrolled identity and one role before it runs. Reject role or identity fields, changed worker code, duplicate identities, stale task bindings and replies from unverified environments. A failed check must disable writes. Prove that the same tools can write to scratch and cannot change the project. Test with distinct processes and an independent verifier. This addresses guide scenarios 3, 6 and 7.

## 2. Make the managed project persistent

Add owner commands to create or import into a new private project, view its state and launch enrolled workers. Keep the existing checkout unchanged. Import existing files as observations with unresolved purposes, contracts and checks. Never approve an import by discovery. Use the same writer for proposals, restores and changes to existing projects. Preserve binary content, folders, file identities, scope and prior versions. Support follow-up tasks without throwing away the project history. Test scenarios 1 and 2 against the installed program.

## 3. Protect verification and track functions

Keep specifications with the designer and store observed signatures, dependencies and implementation history separately. Reject unsupported code or incomplete coverage. Require fresh checks after changes to the assignment, protected cases, verifier, contracts or implementation. Run the ordinary tests in isolation. Compare independent outcomes outside the candidate and require complete results, including negative examples. Repeat scenario 5 across edits, moves, retirement and extraction. Exercise scenario 8 with a matching weak test, a changed expectation and a stale registry.

## 4. Recover and hand off real work

Give each new session current assignments, inventory, function records, open findings and a way to reproduce an exact candidate. Check the registry, accepted snapshot, Git and exports before resuming. Preserve discrepancies and interrupted proposals. Exercise a losing writer, a stopped process and a backup restored into a different directory. Cover scenarios 4, 9 and 10 without a conversation transcript.

## 5. Validate reuse and release

Run the installed workflow with two independent projects, including the per-server preference exercise. Test an already satisfied request, a customized 0.1.0 copy, a reviewed upgrade and rollback. Keep the installation, live IDs and private records out of template copies. Provide reproducible commands, diagnostic errors, migration notes and a verification record. Mark prevention, detection, rejection and remaining gaps separately.

Defer additional code languages, hosted orchestration, a graphical dashboard and automatic upgrades. An isolated test pass cannot certify unrestricted host agents. Publishing and account changes remain owner decisions.

## Implementation handoff

The 0.2.0 build implemented these five stages for owner-enrolled Python programs. The [original verification record](https://github.com/JetKodiak/AgenticScaffold/blob/bcebb515414d2c77398ae110b277f55f9a1f03b7/VERIFICATION.md) lists its tests and limits. The [owner guide](README.md) gives the first run. The [policy reference](MANAGED.md) explains how to issue follow-up assignments.

| Stage | Evidence in this release |
| --- | --- |
| 1 | The VM doctor checked two user numbers. The installed suite tested identity, program and policy restrictions. |
| 2 | The starter import preserved all original bytes. Seven successive assignments kept the history of two assets. |
| 3 | Independent outcomes caught a misleading save and an incorrect calculation. The writer blocked skipped, stale and incomplete checks. |
| 4 | Recovery resumed an interrupted export. A fresh worker reproduced a failure. A second workspace restored the recorded history. |
| 5 | The release suite exercised two different projects and a customized starter. The earlier manager could reopen its host registry after the upgrade rehearsal. |

For another real project, the owner still needs to select the programs and define private cases for that project's requirements. The sample cases are specific to the starter and the server preference.

## Reliability work

The first review paired starter 0.1.1 with manager 0.2.1 on separate branches in [one public repository](https://github.com/JetKodiak/AgenticScaffold). The [compatibility table](INSTALL.md#version-compatibility) lists earlier versions.

| Review item | How to check it |
| --- | --- |
| Template creation | Check the repository's `is_template` setting on GitHub. Use only the default branch for a new project. This setting is separate from the source files. |
| Incomplete discovery | [Starter regression tests](tests/test_template.py) add an undiscovered failure and then restore the package markers. [Guest tests](tests/test_drivers.py) exercise the manager's own discovery check. |
| Installation and version guidance | Follow the [fresh clone instructions](README.md#install-from-a-fresh-clone) without a prior installation. Verify that both starter policies match the four reviewed files. |
| Automated manager tests | The [workflow](.github/workflows/manager.yml) checks the manager with the companion starter on Linux and macOS. Run the separate VM suite on Apple silicon. |
| Decorators and packages | [The installed scenarios](tests/managed_scenarios.py) test a changed decorator, a wrong result and a corrected package with relative imports. The command example uses an offline callback. |

## Second review

Starter 0.1.2 and manager 0.3.0 address the December 22 follow-up review.

| Finding | Result |
| --- | --- |
| Settings modules | The [module case](MANAGED.md#decorated-functions-and-packages) imports a named value in its package and compares it independently. Invalid imports and wrong values block acceptance. |
| Compatibility on both branches | Both workflows record the two revisions. Changes to the source repository's `main` and `manager` branches run the [policy tests](tests/test_template.py). A comment in the pinned runner requires policy review. Template copies skip the companion job. |
| Links and test directories | The runner checks titles and angle-bracket destinations. It rejects a link in the configured test path before importing tests. |
| Starting version | New projects start with origin and template 0.1.2. The manual upgrade trial retains the earlier origin. |
| External installation | The release checker and VM trials share the `AGENTIC_BIN` and `AGENTIC_WORKER` settings. |

### 6. Local coding agent

The [greetings trial](LOCAL_AGENT.md) used a local Qwen model for the implementer. A scripted designer supplied the specifications. A separate verifier checked the candidate after the owner requested it. A fresh model session repaired a failed save using the saved source and failure summary. The manager refused a misdirected proposal and a late response. A final request produced no edit.

## Remaining roadmap

These items remain open. The local client handles one Python file per enrolled implementer. An unrestricted program running under the owner's account can still change host files.

### 7. Rehearse a complete project with independent agents

Give the designer, implementer and verifier separately identified model sessions. Each starts with only its own handoff. Have the designer specify a per-server preference, the implementer submit a candidate and the verifier request checks against private expected outcomes. Keep the protected answers with the owner. Require owner review before acceptance.

Include a candidate that reports success without saving. Confirm rejection, hand the failing revision to a fresh session and have it propose a correction. Compare accepted bytes, exported files and Git history after an interruption and restore. Record who controlled each identity and whether any conversation or tool access crossed roles.

### 8. Extend isolation to Linux and Windows

Portable owner tests on Linux do not establish worker isolation. Evaluate a separate worker backend for each host, including how it restricts file access, network access and credentials. Check path spelling, case handling, links, process termination and atomic publication on that host. Retain inspection-only behavior when a required control is unavailable.

Run the access probes and the full set of acceptance, recovery and handoff scenarios on real hosts. Publish separate results per operating system and identify the exact configuration tested before enabling managed writes.

### 9. Track another programming language

Choose the first language against a real project. Define how its parser records qualified names, signatures, package imports, generated definitions and source locations. Match runtime evidence to those definitions. Exercise moves, renames, extraction, retirement, stale contracts, missing test files and misleading test results. Keep unsupported constructs visible and block acceptance when required evidence is missing.

### Repository organization

Keep the manager on the `manager` branch. If independent releases later justify a separate repository, plan how to preserve history, pin compatible starter revisions and update links and CI before moving it. No repository move is part of this release.
