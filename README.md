# AgenticScaffold

Use this directory to start a Python project with a documented assignment, a local check and a recovery procedure. The included program demonstrates how to recognize an assignment that needs no edit.

## Try a fresh copy

Use Python 3.11 or newer. No packages, account or network connection are needed to run this example. Open a terminal in a trusted copy of the project and run both commands.

```sh
python3 -I -B src/preflight.py pass pass
python3 -I -B scripts/check.py
```

The first command prints `Already satisfied. Leave the program unchanged.` The second checks the configuration, documentation and Python files, then runs the tests. Look for a nonzero test count, `OK` and exit code 0. The [GitHub workflow](.github/workflows/check.yml) runs the same check on pushes and pull requests.

Try `python3 -I -B src/preflight.py pass unknown`. It should print `Unverified. Obtain the missing evidence.` and exit with code 1. The example summarizes the outcomes you supply. It makes no changes to the project.

## Start a project

1. Use GitHub's [template action](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template) on a published template or copy the starter files into a new directory without the original `.git`. Include `.github` and `.gitignore`. Keep the starting release in [scaffold.toml](scaffold.toml).
2. Run the [practice assignment](docs/tasks/README.md) in a new terminal. Record a known good revision in your own project before customization.
3. Describe the first user-visible behavior in [requirements](docs/requirements.md) and its path through the [architecture](docs/architecture.md). Replace `src/preflight.py` and `tests/test_preflight.py` together when the project has its own program and tests. Update the example commands and links at the same time.
4. Give each agent an assignment and the [agent guide](AGENTS.md). Keep secrets, private test cases and live project records outside the starter.

## Before giving an agent write access

The starter runs ordinary checks. If the project requires mandatory controls, the owner must install the compatible manager separately and verify isolation first. If the manager is absent or reports inspection only, limit that session to inspection and diagnostics. See [how acceptance works](docs/decisions/0001-acceptance.md).

The companion manager 0.1.0 can inspect real projects. Its controlled writer runs only in disposable demonstrations. With the executable on your path, run these commands from the root.

```sh
agentic-scaffold doctor
agentic-scaffold init
agentic-scaffold audit
agentic-scaffold resume --json
```

In this version `doctor` exits with code 2 because mandatory control is unavailable. The first `init` records an external inventory. Later runs report differences against that original inventory. The report can contain private paths and source signatures. Keep it out of Git.

## Recover or upgrade

Keep a separate copy of staged, unstaged and untracked work before recovery. For a Git project, open the last known good commit in a separate worktree with `git worktree add --detach ../recovery <commit>`, choosing an unused path. Repeat the checks there and compare the copies before restoring anything. In a managed project, use the manager's recovery procedure and preserve discrepancies for review.

This starter is version 0.1.0. It has no earlier release to migrate. For a later release, compare the original and new templates in a disposable directory. Apply reviewed changes to a copy of the customized project. Preserve `origin_version`, local choices and application tests. Update `template_version` after resolving conflicts. Check a fresh copy and the customized copy, then rehearse rollback before adopting the update.
