# Requirements

These requirements describe the starter example. Replace them with the project's outcomes when retiring the example. Keep the IDs of retained requirements stable. Give a new behavior its own ID and include at least one example that must fail.

## REQ-001. Report the state of an assignment

The [example](../src/preflight.py) accepts one result per checked condition. It writes a summary to the terminal and leaves the project unchanged.

| Observed results | Expected summary | Exit code |
| --- | --- | --- |
| Every result is `pass` | Already satisfied. Leave the program unchanged. | 0 |
| Both `pass` and `fail` | Partially satisfied. Preserve the working cases. | 1 |
| Every result is `fail` | Reproduced failure. Investigate before editing. | 1 |
| Any `unknown` with otherwise valid inputs | Unverified. Obtain the missing evidence. | 1 |
| No results or an invalid result such as `skip` | Explain how to supply valid results. | 2 |

The example only summarizes the inputs. It cannot establish that someone ran the checks or authorize an edit. The [example tests](../tests/test_preflight.py) exercise each outcome.

## REQ-002. Detect an incomplete check

A fresh copy must support the [documented check](../scripts/check.py) without a network connection or local configuration. A missing directory, a broken local inline link or invalid Python must stop the check. An optional link title or angle brackets around a filename must not hide a missing file. The runner must reject a symbolic link in the configured test path before importing tests.

Every `test_*.py` file under the configured tests directory must contribute at least one test case. If `tests/nested/test_save.py` goes undiscovered, the command must name the file and exit with code 1 even when every other test passes. After adding `tests/nested/__init__.py`, a failing test in that file must also produce exit code 1.

The runner must execute the entire discovered suite. An empty suite, failure, error, skip, expected failure or unexpected success must prevent a pass. Independent acceptance stays outside the project.
