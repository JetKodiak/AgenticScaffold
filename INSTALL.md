# Installation and recovery

## Start from source

Follow the [fresh clone instructions](README.md#install-from-a-fresh-clone) for the [manager branch](https://github.com/JetKodiak/AgenticScaffold/tree/manager). In a clean clone, `python3 -I -B install.py bin` builds the owner command. The installed interpreter path must have no spaces. Check `./bin/agentic-scaffold --version` before using it. Host inspection needs no VM. On an Apple silicon Mac, [build the worker](README.md#build-the-isolated-worker) before trying a managed project.

## Version compatibility

| Starter | Manager and policy | Use |
| --- | --- | --- |
| [0.1.2](https://github.com/JetKodiak/AgenticScaffold/tree/ae61b7936cbb1eb76d40bc9afa4aa09ef7d88ec0) | [0.3.0](https://github.com/JetKodiak/AgenticScaffold/tree/210bf2444bc1b4c1efb1ded580d5ec6ff40829a8) | Current import. Checked test paths, titled links, the source repository workflow and eleven contracts. |
| [0.1.1](https://github.com/JetKodiak/AgenticScaffold/tree/6da72a7869b309c0648727e20c19eae7537d851c) | [0.2.1](https://github.com/JetKodiak/AgenticScaffold/tree/a85948179250851760a08b1e16bb3ea154cbe310) | Discovery guard and eleven function contracts. |
| [0.1.0](https://github.com/JetKodiak/AgenticScaffold/tree/b9fcf808105ba1f8c490d7c731e7329957f9e49a) | [0.2.0](https://github.com/JetKodiak/AgenticScaffold/tree/bcebb515414d2c77398ae110b277f55f9a1f03b7) | Original managed import with ten contracts. Its host profile also works with the original inspection tool. |

The 0.3.0 host inspector accepts projects that specify manager 0.1.0, 0.2.0, 0.2.1 or 0.3.0. Each managed import uses exact policy hashes. Keep an existing private project with its recorded command, Python interpreter and worker. A clone does not contain old executables, package caches or project backups. For rollback, save the working installation before upgrading.

### Check a proposed pair

In the source repository, a push or pull request targeting `main` checks the proposed starter against `manager`. The reverse workflow checks the proposed manager against `main`. The jobs print both commit IDs before running. A template copy runs only its own project checks.

To test coordinated changes before publishing, put each candidate in a separate directory. From the proposed manager, run the following command with the path of the trusted starter.

```sh
AGENTIC_TEMPLATE=../AgenticScaffold python3 -I -B -m unittest discover -s tests -p test_template.py -v
```

The [import policy](examples/starter/policy.json) and [guide policy](examples/starter/guide-policy.json) pin `src/preflight.py`, `tests/test_preflight.py`, `scripts/check.py` and `.github/workflows/check.yml`. Review the diff before changing a digest in both policies. If the behavior changed, review the [designer's specifications](examples/starter/design.py), contract digests and expected cases too. CI never updates a pin. For a coordinated release, confirm the two job logs name the intended pair. Rerun a job if it fetched the previous companion revision during publication.

## Build a separate release

Use an Apple silicon Mac with virtualization available, Git, Python 3.11 or later and the Apple command line development tools. Keep the manager and build directories outside the starter and every managed project. Run the commands below from the owner-controlled manager directory.

```sh
build=$(mktemp -d /private/tmp/agentic-build.XXXXXX)
python3 -I -B install.py "$build/bin"
python3 -I -B worker/build.py "$build/bin/worker" --cache "$build/packages"
"$build/bin/agentic-scaffold" managed doctor
AGENTIC_BIN="$build/bin/agentic-scaffold" AGENTIC_WORKER="$build/bin/worker" python3 -I -B tests/release_files.py
```

The installer binds the zip application to the resolved Python executable and refuses an existing command. The worker builder reads [pinned package hashes](worker/packages.json) and downloads the exact ARM64 packages from the [Alpine 3.23 repository](https://dl-cdn.alpinelinux.org/alpine/v3.23/main/aarch64/). It checks each SHA-256 before extracting files. If you kept the packages from a previous build, pass `--offline --cache bin/packages` in place of the cache option above. Missing packages or changed hashes stop the build.

The builder compiles the [Swift launcher](worker/Host.swift), applies a local ad hoc signature with Apple's [virtualization entitlement](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.virtualization) and checks that signature. It builds a Linux kernel image, an initial RAM disk and a manifest. The launcher uses [Apple Virtualization](https://developer.apple.com/documentation/virtualization/running-linux-in-a-virtual-machine). The per-job archive follows the [Linux initramfs format](https://docs.kernel.org/driver-api/early-userspace/buffer-format.html). No network interface or host directory is attached. The guest uses Python 3.12.16. The Mac's Python version can differ.

The build directory above is temporary. Retain the exact tested executable, Python interpreter and worker together in an owner-controlled location for the life of any project using them. Recompiling a launcher may change the runtime identity. The ad hoc signature and file hashes cannot tell you whether an arbitrary downloaded installation is trustworthy. Review the source, inputs and package origin before enrolling a runtime. Treat the bundled image as a local installation. Review upstream licenses before redistributing any binaries.

## Review an upgrade

Keep the earlier installation and back up the project first. Run the [release tests](VERIFICATION.md#repeat-the-checks) against the proposed installation. Inspect the new policy and worker programs. Compare the old and new source with the previous release. Check a restored project in a separate location before changing a live assignment. Keep credentials, VM images, owner cases, project databases and observation histories out of a template copy.

A manager code change, host Python version change or worker release change requires a new owner assignment. A new assignment invalidates outstanding proposals and previous checks for that task. Give each changed worker a fresh program and identity. Reusing an enrolled identity with changed code or a different role fails. If older records no longer reconcile with a new analyzer, retain the earlier installation. Do not rewrite old contracts, snapshots or acceptance records to get past the failure. A schema migration would require a separate reviewed conversion and restore test.

### Review the starter guide update

Run the [starter import](README.md#import-the-starter) first. These values assume the 0.1.2 example, revision 1 and contract generation 11. Check `managed status` before issuing the new assignment. The policy allows an edit only to `README.md`. It adds local diagnostic commands and leaves the starter release, settings and application files alone.

```sh
"$tool" managed assign "$project" --previous STARTER-1 --base 1 --generation 11 \
  --policy examples/starter/guide-policy.json --reason "Add local manager diagnostic commands."
"$tool" managed run "$project" guide-writer
"$tool" managed show "$project" 2
"$tool" managed check "$project" 2
"$tool" managed accept "$project" 2
"$tool" managed audit "$project"
```

If the old section has changed or the update is present, the writer reports that fact and submits nothing. Check the response before using revision 2. The owner check compares the whole README against exactly one approved replacement. Edits outside that section fail. Earlier files remain in `exports/1`. The original source directory stays unchanged. Use the previous verified copy for rollback or submit a reviewed restore operation for an individual file.

## Recover a project

1. Run `"$tool" managed status "$project" --json`. Inspect the assigned task, accepted and exported revisions, proposals, unfinished checks, worker reports and outstanding discrepancies. The JSON may contain private evidence.
2. Run `"$tool" managed resume "$project"`. It checks the registry and retries a pending export after a successful runtime probe. It preserves interrupted staging directories under `interrupted/`. It refuses to overwrite unexplained contents or advance an unexpected Git reference.
3. If the export or Git history differs, preserve the entire original directory, including unexplained files. Compare the findings with the last verified revision. Work on a separate restore. An audit records changed findings and their later reconciliation.
4. A stopped check leaves an unfinished attempt. A later pass cannot clear it. Review the original proposal with `managed show`, submit a fresh proposal against the current base and rerun all required checks. A lost race leaves the old proposal available for review. A session recorded as unfinished may still be running. Inspect its process before starting a replacement.

## Back up and restore

Use a protected destination with enough disk space. The database contains program code, case definitions, file bytes and private evidence. Treat it as sensitive. The backup checks SQLite integrity, references and object hashes. It excludes the original checkout, installed programs outside the database, runtime, unexpected host changes and abandoned staging files. Preserve those separately when needed.

```sh
"$tool" managed backup "$project" "$trial/snapshot.sqlite3"
```

Save the printed SHA-256 independently. To restore, set `saved_digest` to that recorded value and choose a new directory. Use only a backup from a trusted source. The digest detects a changed copy and does not authenticate the person who supplied it.

```sh
"$tool" managed restore "$trial/restored" "$trial/snapshot.sqlite3" --sha256 "$saved_digest"
"$tool" managed audit "$trial/restored"
"$tool" managed status "$trial/restored" --json
```

The restore rebuilds exports and private Git commits, compares their recorded hashes and checks the registry. Compare a known task, file and function revision before continuing. A restore preserves the original project ID. Keep one active writer location for that project. Use a fresh import to start an independent project.
