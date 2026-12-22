# Remaining implementation plan

December 22, 2026. Starting point is the local AgenticScaffold 0.1.0 template and its separately installed manager. The December 7 Project Manager Requirements Guide supplies the ten required scenarios. The December 22 implementation plan sets their order and keeps the writer outside the template.

The existing demonstrations use fixed requests and same-account clients. A real checkout has only inspection commands. Keep that fallback until each stronger control can be tested. Preserve 0.1.0 for rollback.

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

The local 0.2.0 build implements these five stages for owner-enrolled Python programs. [The verification record](VERIFICATION.md) lists the tests, exact release fingerprints and limits. [The owner guide](README.md) gives the first run. The [policy reference](MANAGED.md) explains how to issue follow-up assignments.

| Stage | Evidence in this release |
| --- | --- |
| 1 | The VM doctor checked two user numbers. The installed suite tested identity, program and policy restrictions. |
| 2 | The starter import preserved all original bytes. Seven successive assignments kept the history of two assets. |
| 3 | Independent outcomes caught a misleading save and an incorrect calculation. The writer blocked skipped, stale and incomplete checks. |
| 4 | Recovery resumed an interrupted export. A fresh worker reproduced a failure. A second workspace restored the recorded history. |
| 5 | The release suite exercised two different projects and a customized starter. The earlier manager could reopen its host registry after the upgrade rehearsal. |

For another real project, the owner still needs to select the programs and define the private cases that express that project's requirements. The sample cases are specific to the starter and the server preference. Keep any future model integration outside the owner account's unrestricted tools. Test its identity binding and denial paths in disposable projects before assigning it work.
