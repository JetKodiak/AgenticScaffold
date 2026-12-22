# AgenticScaffold manager 0.3.0

The owner can run assigned programs against a private project, review a proposed revision and accept it after independent checks. The manager stores the files, contracts, decisions and recovery history outside the starter. It runs each program in a new Linux VM on an Apple silicon Mac.

The [local coding trial](LOCAL_AGENT.md) uses a real Ollama model to repair a failed save in a disposable Python project. The model can report a finding or propose one file. The owner decides when to check and accept a proposal. The designer and verifier in this trial are Python programs.

**The VM restrictions apply to programs launched inside the guest.** The local model server runs on the Mac. A person or program with access to the owner's account can still change host files. Keep the owner command, backups and verifier policy private.

## Install from a fresh clone

GitHub contains source only. Use Git and Python 3.11 or later on macOS or Linux. Start in a directory outside any project. If you already cloned the [manager branch](https://github.com/JetKodiak/AgenticScaffold/tree/manager), run the last two commands in that directory.

```sh
git clone --single-branch --branch manager https://github.com/JetKodiak/AgenticScaffold.git AgenticScaffoldManager
cd AgenticScaffoldManager
python3 -I -B install.py bin
./bin/agentic-scaffold --version
```

Expect `0.3.0`. The installer preserves an existing executable. See [installation and recovery](INSTALL.md) for upgrades. You can now [inspect a host checkout](#inspect-a-host-checkout).

The [starter on main](https://github.com/JetKodiak/AgenticScaffold/tree/main) is a separate template. To run the compatibility tests or import the example, place the [0.1.2 starter](https://github.com/JetKodiak/AgenticScaffold/tree/ae61b7936cbb1eb76d40bc9afa4aa09ef7d88ec0) beside this manager. Skip the clone command if it is already there.

```sh
git clone --single-branch --branch main https://github.com/JetKodiak/AgenticScaffold.git ../AgenticScaffold
python3 -I -B -m unittest discover -s tests -v
```

If you keep the starter elsewhere, set `AGENTIC_TEMPLATE` to the absolute path of the trusted copy before testing. The tests run that copy's code. The [manager workflow](.github/workflows/manager.yml) runs the portable suite on Linux and macOS. The [starter workflow](https://github.com/JetKodiak/AgenticScaffold/blob/main/.github/workflows/check.yml) also checks changes to `main` against both manager policies in the source repository. Neither workflow needs a VM or a model.

## Build the isolated worker

The managed examples require an Apple silicon Mac with virtualization enabled, the Apple command line development tools and a network connection for the first build. Run these commands in the manager directory after installing the owner command.

```sh
python3 -I -B worker/build.py bin/worker --cache bin/packages
tool=./bin/agentic-scaffold
"$tool" managed doctor
```

Stop if either guest fails any of the 21 checks. The host command `doctor` and the VM command `managed doctor` have different scopes.

## Try a first project

In the same shell, create a new temporary directory for each trial.

```sh
trial=$(mktemp -d /private/tmp/agentic-example.XXXXXX)
project="$trial/greetings"
"$tool" managed create "$project" --policy examples/greetings/policy.json
"$tool" managed run "$project" designer
"$tool" managed run "$project" builder
"$tool" managed show "$project" 1
"$tool" managed check "$project" 1
"$tool" managed accept "$project" 1
"$tool" managed audit "$project"
```

The empty project starts at revision 0. The designer submits two contracts. The builder proposes the preference module. The verifier checks storage on two servers across ten separate boots. Accept only after reviewing the diff and evidence. The last command should report accepted revision 1, exported revision 1 and current checks. Read the result in `"$project/exports/1/greetings.py"`. Repeat the builder command to see a report with no new proposal.

For ongoing work choose a durable private location outside any Git checkout, with an existing parent directory. A system cleanup can remove a trial under `/private/tmp`.

## Reproduce a false success

Use the same shell and a new private project. Two commands should fail in this example. The faulty program replies `saved` without saving a setting.

```sh
project="$trial/fault"
"$tool" managed create "$project" --policy examples/greetings/policy.json
"$tool" managed run "$project" designer
"$tool" managed run "$project" builder --input examples/greetings/fault.json
"$tool" managed check "$project" 1
"$tool" managed accept "$project" 1
"$tool" managed run "$project" successor --revision 1
"$tool" managed resume "$project"
```

Check and accept should both exit with code 1. The successor reads the recorded findings and reproduces the failed reload. The accepted revision stays at 0. Submit a corrected proposal and check it separately.

```sh
"$tool" managed run "$project" builder
"$tool" managed check "$project" 2
"$tool" managed accept "$project" 2
"$tool" managed status "$project" --json
```

The private JSON includes the rejected proposal. Treat the report as sensitive. Never include it in the starter or public Git history.

## Import the starter

Use a reviewed copy with no secrets. The [starter policy](examples/starter/policy.json) pins the 0.1.2 example, its tests, check command and workflow. Those four files must have the expected bytes. The implementer in this assignment has no edit permissions. For an earlier starter, keep the corresponding manager and policy from the [version table](INSTALL.md#version-compatibility).

```sh
project="$trial/starter"
"$tool" managed init "$project" --source ../AgenticScaffold --policy examples/starter/policy.json
"$tool" managed run "$project" designer
"$tool" managed run "$project" adopter
"$tool" managed show "$project" 1
"$tool" managed check "$project" 1
"$tool" managed accept "$project" 1
"$tool" managed audit "$project"
```

An import starts with unresolved purposes, contracts and validation. The accepted tree stays empty until review succeeds. Repeating `managed init` shows the existing project and ignores the supplied policy and source. The manager leaves the source directory alone. It does not watch for later changes there. Review extra files and pass a JSON object mapping each extra path to its purpose with `--input` on the adopter command. If the existing program differs, design a separate assignment for it.

[The upgrade rehearsal](INSTALL.md#review-the-starter-guide-update) changes only the guide in a managed copy. It preserves custom notes, settings and the previous revision.

## Inspect a host checkout

The original commands remain available without a VM. They record observations in the owner's private state directory. They neither enroll workers nor accept changes.

```sh
./bin/agentic-scaffold doctor
./bin/agentic-scaffold init --project ../AgenticScaffold
./bin/agentic-scaffold audit --project ../AgenticScaffold
./bin/agentic-scaffold resume --project ../AgenticScaffold --json
```

Host `doctor` returns 2 because the host checkout has no mandatory write restrictions. Host `check` reports static diagnostics. On a trusted project only, add `--run-trusted` to run its ordinary command in a restricted copy. Even a clean host check returns 2 because it lacks a protected decision. Host inspection keeps its baseline in `~/.local/state/agentic-scaffold/` or the supplied `--state-home`. It does not back up file contents.

## Owner reference

- [Assignments and worker requests](MANAGED.md) describes policy fields, file operations and independent cases.
- [Installation and recovery](INSTALL.md) covers backups, restore, reviewed upgrades and rollback.
- [Design and limitations](DESIGN.md) describes who can write, what an audit establishes and what remains uncertain.
- [Verification record](VERIFICATION.md) maps the ten required scenarios to repeatable checks.
- [Implementation plan](IMPLEMENTATION_PLAN.md) records completed work and the [remaining roadmap](IMPLEMENTATION_PLAN.md#remaining-roadmap).
