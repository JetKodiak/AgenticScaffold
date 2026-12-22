# Architecture

The starter uses Python's standard library. The [example](../src/preflight.py) parses the results supplied on the command line, summarizes them and prints one message. It neither reads project state nor writes files. It has no dependency on tests or on an installed manager.

The [check command](../scripts/check.py) reads [scaffold.toml](../scaffold.toml), checks the layout and local Markdown file links, compiles Python source in memory and runs the ordinary tests. Tests can import modules from the source directory.

The link check covers inline destinations in the README, agent guide and Markdown files under `docs`. It reads optional titles, angle brackets around names with spaces and percent escapes. It checks that the local path exists inside the project. It skips external URLs and does not resolve headings or reference labels.

The runner checks each part of the configured test directory for symbolic links before resolving the path. It lists `test_*.py` files before discovery, checks the defining module of each discovered test case against that list, then compares the number of tests run with the size of the suite. Use valid module names and put an `__init__.py` in each nested test directory. Define at least one `unittest.TestCase` with a test method per test file. Give helper modules a different prefix. Test directories and test files must not be symbolic links.

## Managed projects

The owner installs the manager outside the project. The manager supplies the assignment and read-only view. The designer defines contracts, the implementer submits scoped changes and a separate verifier checks the candidate. Only the manager can publish an accepted revision in a controlled environment.

Keep the manager's policy, credentials, registry, history, private tests and local databases outside the project. See [decision 0001](decisions/0001-acceptance.md). The template contains no credentials and does not install a writer or restrict access by itself.

When replacing the example, describe where a request enters your program, which modules may call each other, where data persists and how failures reach the caller.
