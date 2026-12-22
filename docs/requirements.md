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

A fresh copy must support the [documented check](../scripts/check.py) without a network connection or local configuration. A missing directory, a broken local file link, invalid Python, an empty suite, a failure or a skipped test must stop the check. Independent acceptance stays outside the project.
