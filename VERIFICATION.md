# Verification record

Local manager 0.2.0, December 22, 2026. Tests used disposable projects on an Apple silicon Mac with macOS 27.3 and Git 2.54.0. The installed command uses Python 3.15.0. The worker uses Python 3.12.16.

The 39 local tests passed separately under Python 3.11.18, 3.12.1, 3.13.7, 3.14.11 and 3.15.0. The six [installed VM scenarios](tests/managed_scenarios.py) passed under both 3.11.18 and 3.15.0. The legacy `proof` and `exercise` demonstrations also passed with their own macOS process restrictions. An enclosing sandbox initially prevented the nested `sandbox-exec` launch. The service reported it unavailable. The rerun used the normal owner environment.

## What the ten scenarios demonstrated

Each row corresponds to section 9 of the December 7 Project Manager Requirements Guide. The VM tests launched the installed command in new processes. The two example assignments used separate scripted designers, implementers and reviewers. Test-only workers also sent deliberately invalid requests. All changes, interruptions and host discrepancies took place in disposable fixtures.

| # | Control | Observed outcome |
| --- | --- | --- |
| 1 | Authorized changes | The writer recorded matching bytes, IDs, history and versions for the text and binary files. An unrelated file check could not cover an edit. |
| 2 | File history | Seven assignments exercised creation, editing, rename, move, archive, restore, deletion and another restore. Both IDs survived. The losing proposal's bytes could be recovered with `managed show`. |
| 3 | Prevention | Two independent boots each passed 21 access checks. Direct creation, edit, rename, deletion, permission changes and a scratch symlink failed against protected files. Shell, Python subprocess, sed, install and vi succeeded in scratch and failed against the project. The vi check confirmed the denial message and unchanged bytes because exit status alone was misleading. |
| 4 | Detection | An owner fixture changed a file, removed another, added a directory and later changed Python definitions. Audits named missing and unexpected entries and functions. A separate restore left the discrepant export untouched. The audit retained the original finding after reconciliation. |
| 5 | Function history | The manager recorded a function, changed its body, extracted a helper, moved the module, changed the function into a renamed method, added a nested definition and retired the helper. Runtime observations included calls to the helper and nested function. The original ID and contract history survived. |
| 6 | Prevention | The implementer could not alter control files, submit contracts, issue an assignment or request acceptance through the ordinary worker command. The VM received neither the owner database nor Git administration. |
| 7 | Role separation | Duplicate program bindings, supplied identity or role fields, changed code under an existing identity, designer proposals and role swaps failed. The frozen program kept working after the fixture changed its original source file. |
| 8 | Rejection at acceptance | A wrong calculation passed a weak ordinary test and failed the independent outcomes. A skipped test, missing helper contract, signature mismatch, changed expectation, old generation, damaged receipt and stale registry blocked a clean decision. |
| 9 | Recovery | The writer rejected a delayed worker after another proposal won. The VM project survived termination immediately after the decision committed. Resume exported the accepted bytes and Git history. Separate [writer tests](tests/test_writer.py) interrupt ten publication stages. [Evidence tests](tests/test_managed.py) kill a verifier and complete a competing proposal during a check. |
| 10 | Continuity | A new program used only the selected proposal and saved handoff to reproduce a failed preference write. It found two contracts, one file and the failed steps. The restored project matched the complete owner report, including rejected work. |

The preference assignment checked the default on A, disabling and repeated disabling, refusal of an unauthorized update, rejection of a numeric value, a failed storage write, re-enabling, reloads and a change on B. The alternate implementation passed all ten steps. The false-success version failed nine. Revision 1 stayed unaccepted. Corrected revision 2 passed and survived recovery. A repeat builder run submitted no edit.

The original starter had 20 observed paths and ten Python definitions. It passed eleven required checks including the four named ordinary tests. The accepted files matched the source byte for byte. A customized copy kept its notes and local settings through a reviewed guide update. A second import received a new project ID and independent file identities. The [migration check](tests/migration.py) used the actual 0.1.0 and 0.2.0 commands against the same host observation registry. Both retained its baseline and detected a later fixture edit.

## What remains unverified

The controls apply to workers launched inside the configured Linux VMs. They do not apply to unrestricted host tools. No remote AI service, independent human identity system, hostile guest escape test, hosted GitHub runner, power-loss simulation or disk-failure test was involved. The tests do not prove that arbitrary Python is fully observable or that the guest driver resists a hostile program faking its own runtime observations. Review [limits and trust assumptions](DESIGN.md) before using these controls.

## Storage trial

The VM accepted and read back an 8 MiB generated binary. A separate writer trial changed one byte and restored the original. These are logical byte counts for one trial. Git metadata can vary slightly.

| State | Registry and objects | Exported files | Git |
| --- | ---: | ---: | ---: |
| Empty | 81,920 | 0 | 324 |
| First version | 8,478,720 | 8,388,608 | 8,391,718 |
| One-byte change | 16,875,520 | 16,777,216 | 16,783,112 |
| Restore | 16,875,520 | 25,165,824 | 16,783,277 |

## Repeat the checks

Run these from the owner-controlled manager directory. The starter should be beside it or identified by `AGENTIC_TEMPLATE`. Use the interpreter that built the command for the process interruption test. It compares the installed manager with the local source before allowing a write.

```sh
python3 -I -B -m unittest discover -s tests -v
python3 -I -B tests/managed_scenarios.py -v
python3 -I -B tests/measure_assets.py
python3 -I -B tests/release_files.py
python3 -I -B tests/migration.py bin/rollback-0.1.0/bin/agentic-scaffold bin/agentic-scaffold ../AgenticScaffold
./bin/agentic-scaffold proof
./bin/agentic-scaffold exercise
shasum -a 256 -c bin/SHA256SUMS
```

For a separate build, set `AGENTIC_BIN` to its executable and `AGENTIC_WORKER` to the matching runtime directory. The VM scenarios fail if the required worker is unavailable. The local suite alone does not demonstrate VM enforcement.

## Tested build

| Component | SHA-256 |
| --- | --- |
| Installed zip application | `77b91ed018692bf2fbdbfa3eea2f1272719284ebb4771f1353361b7be13e7cd6` |
| Canonical manager module inventory | `20ac2f951dadad8f9b9fbbaf2e7de526fc23806c51316a924e2d5a8fca7c75b4` |
| Canonical worker manifest | `0cae2214a9013c96895c4cef0d20066ee02309314ca9a506e33a42dc2fc1a844` |
| Earlier 0.1.0 executable | `6d657e61fc8bb2e6efba7f974c88c0363b5515f4f000a7d2fe8c374be8563ed1` |

The canonical values hash compact, key-sorted JSON. The local checksum list covers the literal bytes, including the raw manifest file. A rebuilt zip application or launcher can have different bytes. Preserve the installed copies for recovery.
