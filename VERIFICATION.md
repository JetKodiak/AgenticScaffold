# Verification record

Local manager 0.3.0, December 22, 2026. Tests used disposable projects on an Apple silicon Mac with macOS 27.3 and Git 2.54.0. The installed command uses Python 3.15.0. The worker uses Python 3.12.16. The [0.2.1 record](https://github.com/JetKodiak/AgenticScaffold/blob/a85948179250851760a08b1e16bb3ea154cbe310/VERIFICATION.md) describes the earlier build.

All 65 portable tests passed locally under Python 3.12.1, 3.13.7 and 3.15.0. All seven [installed VM scenarios](tests/managed_scenarios.py) passed under host Python 3.15.0. The separate [local coding trial](tests/live_agent.py) and the legacy `proof` and `exercise` demonstrations also passed. See [manager workflow runs](https://github.com/JetKodiak/AgenticScaffold/actions/workflows/manager.yml) and [starter workflow runs](https://github.com/JetKodiak/AgenticScaffold/actions/workflows/check.yml) for separate hosted results.

The hosted macOS jobs use [GitHub's Intel macOS 26 runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners). The [first two attempts on Apple silicon](https://github.com/JetKodiak/AgenticScaffold/actions/runs/51145297680) ended in the queue because no hosted runner took the jobs. The hosted jobs test portable behavior on Python 3.11 and 3.15. The VM and model trials require a separate Apple silicon Mac.

## Local coding trial

The [trial](LOCAL_AGENT.md) used Ollama 0.40.6 and the local `qwen3.5:9b` build pinned in the [policy](examples/greetings/agent-policy.json). All four model requests used separate sessions. The designer, deliberate fault and verifier were scripted. A new process reproduced the failure without a chat transcript.

| Step | Observed outcome |
| --- | --- |
| Faulty save | The builder returned `saved` with empty storage. Nine of ten steps failed. Check and acceptance both refused revision 1. |
| Wrong destination | A test adapter redirected a real model proposal to `other.py`. The manager rejected the substitution. Only proposal 1 existed and revision 0 remained accepted and exported. |
| Fresh repair | The model received the failed file, public step labels and approved assignment. It proposed only `greetings.py` as revision 2. All ten checks passed. The final reload preserved A enabled and B disabled. |
| Late response | A second repair started against revision 0. The owner accepted revision 2 while it was running. The writer refused the late response as stale. |
| Satisfied request | The next model session issued a report. The accepted and exported revisions stayed at 2. The export matched the proposed bytes and the full audit found no discrepancies or unfinished sessions. |

The accepted module in this run had SHA-256 `8213724f209aec641f8a9aace56587ffb514e6b4156e12fa3906bb5c03c81693`. A repeat need not produce identical code. The local runner returned HTTP 501 for both schema and JSON format options during development. The released client asks for JSON in the prompt and validates the entire response itself. The [portable tests](tests/test_coding.py) simulated invalid paths, changed bytes, a disconnect, reassignment and a changed contract generation. [Protocol tests](tests/test_local_model.py) simulated remote or changed models, malformed replies, redirects and timeouts.

## Review regressions

The [template checks](tests/test_template.py) verified the four reviewed file digests and eleven designer contracts against both import policies. A comment added to the runner in a temporary copy passed the ordinary suite and failed the policy comparison. A missing link with a title or an angle-bracketed filename stopped the runner. A linked test root or ancestor failed before the test fixture could create its marker. The fresh origin matched 0.1.2. A customized older project retained its original version.

The [package test](tests/managed_scenarios.py) loaded `RATE` from a settings module that used a relative import. With `RATE = 7`, the service still returned 6. The independent module check caught the wrong value. A broken import reported `ModuleNotFoundError`. The verifier refused both proposals and accepted the corrected value of 6. The [release checker](tests/release_files.py) verified the installed command and worker from separate directories.

The [starter tests](tests/test_template.py) put a failing test two levels below the test root. Without either package marker, the runner reported the missing file and exited with code 1. With both markers it executed the failure. After the test was corrected, five tests passed without changing any files. Empty modules, invalid module names and filtering by a package's `load_tests` hook also blocked a pass.

The [guest driver tests](tests/test_drivers.py) exercised properties, setters, deleters, cached properties, class and static methods, relative imports and an async callback. An incorrect runtime line failed identification. A VM assignment rejected a mismatched decorator and an incorrect calculation, then accepted the corrected package and recorded the property calling its helper. The command registration example used an offline fixture. No third-party bot library or live service ran.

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

The [0.1.2 starter](https://github.com/JetKodiak/AgenticScaffold/tree/ae61b7936cbb1eb76d40bc9afa4aa09ef7d88ec0) has eleven Python definitions. Its four named tests passed and the imported files matched the source byte for byte. A customized copy kept its notes and local settings through a reviewed guide update. A second import received a new project ID and independent file identities. The [migration check](tests/migration.py) opened earlier host inspection records with 0.3.0, then reopened them with their original 0.1.0, 0.2.0 and 0.2.1 commands in separate trials. All retained the baseline and detected a later fixture edit.

## What remains unverified

The VM controls apply to programs launched inside the configured Linux guests. The owner must trust the host and local model server. Hosted workflows run portable tests only. The trial used one model for implementation. Independent AI designers and verifiers, human authentication, remote model services, hostile guest escapes, power loss and physical disk failures remain untested. The tests do not prove that arbitrary Python is fully observable or that the guest driver resists a hostile program faking its own runtime observations. Review [limits and trust assumptions](DESIGN.md) before using these controls.

## Storage trial

The VM accepted and read back an 8 MiB generated binary. A separate writer trial changed one byte and restored the original. These are logical byte counts for one trial. Git metadata can vary slightly.

| State | Registry and objects | Exported files | Git |
| --- | ---: | ---: | ---: |
| Empty | 81,920 | 0 | 323 |
| First version | 8,478,720 | 8,388,608 | 8,391,716 |
| One-byte change | 16,875,520 | 16,777,216 | 16,783,112 |
| Restore | 16,875,520 | 25,165,824 | 16,783,280 |

## Repeat the checks

Run these portable checks from a trusted manager directory with the [starter](https://github.com/JetKodiak/AgenticScaffold/tree/main) beside it or identified by `AGENTIC_TEMPLATE`.

```sh
python3 -I -B -m unittest discover -s tests -v
python3 -I -B tests/measure_assets.py
```

On an Apple silicon Mac, [install the command and build the worker](README.md#install-from-a-fresh-clone) first. Use the same Python interpreter to run the installed scenarios. The interruption test compares the installed manager with the local source before allowing a write.

```sh
python3 -I -B tests/managed_scenarios.py -v
python3 -I -B tests/release_files.py
./bin/agentic-scaffold proof
./bin/agentic-scaffold exercise
```

For a separate build, the release file checker, VM scenarios and live trial accept `AGENTIC_BIN` for the executable and `AGENTIC_WORKER` for the worker directory. Without an override the checker looks for `worker` beside the selected executable. The VM scenarios fail if the worker is unavailable. To run the optional local coding trial, follow [the setup instructions](LOCAL_AGENT.md) and run `python3 -I -B tests/live_agent.py`.

To check host inspection rollback, set `previous` to a saved 0.1.0, 0.2.0 or 0.2.1 executable and `old_starter` to the corresponding [earlier starter](INSTALL.md#version-compatibility). Run `python3 -I -B tests/migration.py "$previous" bin/agentic-scaffold "$old_starter"`. This test creates its own disposable registry.

## Tested build

| Component | SHA-256 |
| --- | --- |
| Installed zip application | `14b4cdc0e6c7034d6df7204299fec238c862d7cc7ef0706a08e091d0de7b7b20` |
| Canonical manager module inventory | `61f7c605d4bc33bdc98819b1c156f60eb29261b22585f6018ea54f404212a943` |
| Canonical worker manifest | `0cae2214a9013c96895c4cef0d20066ee02309314ca9a506e33a42dc2fc1a844` |
| Earlier 0.2.1 executable | `e6a8f322ce30e066ef7536567d94f80d502050290b540b9e6655cd3bde1df105` |

The canonical values hash compact, key-sorted JSON. The local checksum list covers the literal bytes, including the raw manifest file. A rebuilt zip application or launcher can have different bytes. Preserve the installed copies for recovery.
