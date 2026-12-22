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

1. Open [JetKodiak/AgenticScaffold](https://github.com/JetKodiak/AgenticScaffold) and choose **Use this template**. Leave **Include all branches** unchecked so the new repository contains only `main`. See [GitHub's instructions](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template). For a manual copy, include `.github` and `.gitignore`, and leave out `.git`.
2. Run the [practice assignment](docs/tasks/README.md) in a new terminal. Record a known good revision in your own project before customization.
3. Describe the first user-visible behavior in [requirements](docs/requirements.md) and its path through the [architecture](docs/architecture.md). Replace `src/preflight.py` and `tests/test_preflight.py` together when the project has its own program and tests. Update the example commands and links at the same time.
4. Give each agent an assignment and the [agent guide](AGENTS.md). Keep secrets, private test cases and live project records outside the starter.

Use `test_*.py` for modules that define tests and put an `__init__.py` in every nested test directory. The check names any test files that contribute no cases. See [how discovery works](docs/architecture.md).

## Before giving an agent write access

The starter runs ordinary checks. If the project requires mandatory controls, the owner must install the compatible manager separately and verify isolation first. If the manager is absent or reports inspection only, limit that session to inspection and diagnostics. See [how acceptance works](docs/decisions/0001-acceptance.md).

For this 0.1.2 starter, use the [manager 0.3.0 branch](https://github.com/JetKodiak/AgenticScaffold/tree/manager) and follow the [installation guide](https://github.com/JetKodiak/AgenticScaffold/blob/manager/INSTALL.md). Clone it into a separate directory. The owner can inspect a checkout on macOS or Linux. Isolated workers require an Apple silicon Mac. Only programs the manager launches in those workers have the tested restrictions.

In the source repository, a change to either branch runs the manager's compatibility tests against the other branch. The tests compare four files with both approved policies and check the guide change against this README. A change to a pinned file requires an explicit policy review. Projects created from the template skip this job and keep their ordinary checks.

The optional [local coding trial](https://github.com/JetKodiak/AgenticScaffold/blob/manager/LOCAL_AGENT.md) gives a model one Python module to repair in a disposable project. The owner reviews its proposal and requests independent checks before acceptance. The starter never contacts a model.

For an earlier project, use the compatible pair in the [version table](https://github.com/JetKodiak/AgenticScaffold/blob/manager/INSTALL.md). Keep private inventories and verification evidence outside Git.

## Recover or upgrade

Keep a separate copy of staged, unstaged and untracked work before recovery. For a Git project, open the last known good commit in a separate worktree with `git worktree add --detach ../recovery <commit>`, choosing an unused path. Repeat the checks there and compare the copies before restoring anything. In a managed project, use the manager's recovery procedure and preserve discrepancies for review.

A fresh copy starts with `origin_version` and `template_version` both set to 0.1.2. To upgrade a customized project, compare its base, such as [starter 0.1.1](https://github.com/JetKodiak/AgenticScaffold/tree/6da72a7869b309c0648727e20c19eae7537d851c), with the new release. Apply the changes to a separate copy. Preserve the original `origin_version`, local choices and application tests. Update `template_version` and `manager_version` after resolving conflicts. Run the checks in both copies and keep the earlier one for rollback.
