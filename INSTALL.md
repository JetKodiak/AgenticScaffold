# Installation and recovery

## Use the local installation

Open the manager directory in Terminal. Run `./bin/agentic-scaffold --version` and `./bin/agentic-scaffold managed doctor`. The installed version is 0.2.0. The doctor should return two sets of 21 passing checks. The command uses the adjacent `bin/worker` directory. No login item, privileged host service or PATH change is needed.

The local recovery copy under `bin/rollback-0.1.0` contains the earlier owner command, source and tests. Use the old command only for its inspection data and disposable demonstrations. A 0.2.0 private project requires a compatible 0.2.0 manager and its enrolled runtime.

## Build a separate release

Use an Apple silicon Mac with virtualization available, Git, Python 3.11 or later and the Apple command line development tools. Keep the manager and build directories outside the starter and every managed project. Run the commands below from the owner-controlled manager directory.

```sh
build=$(mktemp -d /private/tmp/agentic-build.XXXXXX)
python3 -I -B install.py "$build/bin"
python3 -I -B worker/build.py "$build/bin/worker" --cache "$build/packages"
"$build/bin/agentic-scaffold" managed doctor
```

The installer binds the zip application to the resolved Python executable. It refuses an existing command. The worker builder reads [pinned package hashes](worker/packages.json) and downloads the exact ARM64 packages from the [Alpine 3.23 repository](https://dl-cdn.alpinelinux.org/alpine/v3.23/main/aarch64/). It checks each SHA-256 before extracting files. The local installation retains the verified packages under `bin/packages`. Pass `--offline --cache bin/packages` instead of the cache option above for an offline rebuild. Missing packages or changed hashes stop the build.

The builder compiles the [Swift launcher](worker/Host.swift), applies a local ad hoc signature with Apple's [virtualization entitlement](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.virtualization) and checks that signature. It builds a Linux kernel image, an initial RAM disk and a manifest. The launcher uses [Apple Virtualization](https://developer.apple.com/documentation/virtualization/running-linux-in-a-virtual-machine). The per-job archive follows the [Linux initramfs format](https://docs.kernel.org/driver-api/early-userspace/buffer-format.html). No network interface or host directory is attached. The guest uses Python 3.12.16. The Mac's Python version can differ.

The build directory above is temporary. Retain the exact tested executable, Python interpreter and worker together in an owner-controlled location for the life of any project using them. Recompiling a launcher may change the runtime identity. The ad hoc signature and file hashes cannot tell you whether an arbitrary downloaded installation is trustworthy. Review the source, inputs and package origin before enrolling a runtime. Treat the bundled image as a local installation. Review upstream licenses before redistributing any binaries.

## Review an upgrade

Keep the earlier installation and back up the project first. Run the [release tests](VERIFICATION.md#repeat-the-checks) against the proposed installation. Inspect the new policy and worker programs. Compare the old and new source with the previous release. Check a restored project in a separate location before changing a live assignment. Keep credentials, VM images, owner cases, project databases and observation histories out of a template copy.

A manager code change, host Python version change or worker release change requires a new owner assignment. A new assignment invalidates outstanding proposals and previous checks for that task. Give each changed worker a fresh program and identity. Reusing an enrolled identity with changed code or a different role fails. If older records no longer reconcile with a new analyzer, retain the earlier installation. Do not rewrite old contracts, snapshots or acceptance records to get past the failure. A schema migration would require a separate reviewed conversion and restore test.

### Review the starter guide update

Run the [starter import](README.md#import-the-starter) first. These values assume the original example, revision 1 and contract generation 10. Check `managed status` before issuing the new assignment. The policy allows an edit only to `README.md`. It leaves the starter release, local settings and application files alone.

```sh
"$tool" managed assign "$project" --previous STARTER-1 --base 1 --generation 10 \
  --policy examples/starter/guide-policy.json --reason "Document manager 0.2.0."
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
