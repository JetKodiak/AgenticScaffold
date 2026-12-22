# Architecture

The starter uses Python's standard library. The [example](../src/preflight.py) parses the results supplied on the command line, summarizes them and prints one message. It neither reads project state nor writes files. It has no dependency on tests or on an installed manager.

The [check command](../scripts/check.py) reads [scaffold.toml](../scaffold.toml), checks the layout and local Markdown file links, compiles Python source in memory and runs the ordinary tests. Tests can import modules from the source directory. Put nested tests in packages with an `__init__.py` so discovery can find them.

## Managed projects

The owner installs the manager outside the project. The manager supplies the assignment and read-only view. The designer defines contracts, the implementer submits scoped changes and a separate verifier checks the candidate. Only the manager can publish an accepted revision in a controlled environment.

Keep the manager's policy, credentials, registry, history, private tests and local databases outside the project. See [decision 0001](decisions/0001-acceptance.md). The template contains no credentials and does not install a writer or restrict access by itself.

When replacing the example, describe where a request enters your program, which modules may call each other, where data persists and how failures reach the caller.
