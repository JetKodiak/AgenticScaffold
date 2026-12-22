# Assignments and worker requests

Start with the [two working examples](README.md) and the [greetings policy](examples/greetings/policy.json). This document describes the JSON exchanged between an owner, an enrolled Python program and the writer. The host command belongs to the owner. A worker never receives it.

## Owner commands

Use `./bin/agentic-scaffold managed` before each command below. Add `--json` for the complete private report. Commands that launch a VM accept `--runtime DIR` to select an owner-reviewed installation. An existing assignment requires its original runtime fingerprint.

| Command | Effect |
| --- | --- |
| `doctor` | Boots two workers and tests each tool against protected files and writable scratch space. |
| `create DIR --policy FILE [--source ROOT]` | Creates a new private project and optionally imports observed files. It refuses an existing location. |
| `init DIR --policy FILE [--source ROOT]` | Creates a project or reports the existing project without changing its assignment. |
| `assign DIR --policy FILE --previous TASK --base N --generation G --reason TEXT` | Records a new task and replaces current permissions and cases after comparing the supplied state. |
| `run DIR NAME [--input FILE]` | Launches the named enrolled worker with optional JSON input to request one action. |
| `run DIR NAME --revision N` | Shows an exact historical or competing revision to the worker. It may only report findings. |
| `code DIR NAME [--repair N]` | Starts one [local model session](LOCAL_AGENT.md) for the enrolled Python file. A repair reads a current failed proposal from the journal. |
| `show DIR N` | Displays the proposed changes, contracts, observations and revision seal. Large or binary differences have fingerprints. |
| `show DIR N --path NAME` | Returns the exact prior file as base64, with its ID, path and hash. |
| `check DIR N` | Asks the enrolled verifier to request the protected checks for one current proposal. |
| `accept DIR N` | Asks the verifier for a decision. The writer checks all recorded attempts, permissions and versions again. |
| `status DIR` | Reports current state and the next action. The JSON also includes historical assignments, contracts, files, functions, proposals and results. |
| `audit DIR` | Checks historical and current snapshots, Git, exports and receipts. Records new or resolved discrepancies. |
| `resume DIR` | Reconciles durable state and finishes a pending export when safe. |
| `backup DIR FILE` | Writes an exclusive database backup and reports its SHA-256. |
| `restore NEW_DIR FILE --sha256 HASH` | Verifies a backup and reconstructs it separately. |
| `fingerprints FILE` | Computes contract digests for an independently reviewed JSON mapping of IDs to full specifications. |

A successful command exits with code 0. A refusal, discrepancy or failed check returns 1. An unavailable worker at launch or a usage error returns 2. If a required case becomes unavailable during verification, the manager records that case and fails the check. An inspection or proposal can succeed while validation is still open. Use `checks_current`, `synchronized`, the accepted revision and case details to distinguish those states.

## Prepare an assignment

Keep the policy and programs together in an owner-controlled directory outside both the import and the private project. Programs must be plain UTF-8 Python files without shared hard links or group or public write access. Use a unique task name and describe observable requirements and negative examples. All policy keys below are required.

| Key | Value |
| --- | --- |
| `task`, `request` | A fresh task ID and the requested outcome. |
| `workers` | A mapping of identities to objects with `role` and relative `program` paths. Assign one designer, one verifier and at least one implementer. A local coding implementer also has an `agent` object with `model`, `digest` and `path`. |
| `editable` | Exact project-relative paths the implementer may change, including both ends of any move or restore. |
| `designable` | Additional Python modules where the designer may revise specifications without granting file edit access. |
| `operations` | An explicit list of allowed file operations. Use an empty list for adoption without edits. |
| `contracts` | SHA-256 digests keyed by stable function ID. Include retired specifications. Use an empty object for a data-only project. |
| `cases` | Named independent checks with inputs, coverage and expected outcomes. |

The owner and verifier should agree on outcomes before opening a candidate. Prepare the expected specification mapping from the designer's reviewed design. Run `managed fingerprints` on that mapping. Copy its `contracts` field into the policy. The digest is SHA-256 of sorted, compact, ASCII-escaped JSON for each specification. Exact strings and list order matter. The writer records the designer's separate submission. Changing any specification invalidates existing evidence, even if the Python signature stays the same.

The manager freezes the enrolled program bytes, role and user number. Modifying the file on the Mac cannot replace the stored worker. A previously enrolled name must keep the same code and role. A program digest cannot gain a second identity. Provide a new, distinct program and identity for a replacement. A new program does not prove a different person wrote it. The owner is responsible for independent enrollment and reviewing the cases.

An enrolled coding worker keeps its original model tag, model digest and assigned file across tasks. It uses `code` and a [limited handoff](LOCAL_AGENT.md#what-the-model-receives). It cannot use the general worker command or accept a separate input file.

## Write a worker

Use the guest's Python standard library. The program starts in `/project`, can write in `/scratch`, and receives one JSON object on stdin. Print one JSON reply on stdout. A nonzero process exit, invalid JSON, duplicate fields, unsupported keys or an excessive response prevent a request. Do not pass secrets or privileged instructions in `--input`.

The ordinary `run` handoff includes the role and task, accepted base, contract generation, selected view, scope, file inventory, function records, designer specifications, required check names, proposal summaries, stale flags, failed step names, reports and the next action. `changes` contains a bounded diff when reviewing a revision. The program sees public requirements and case names. The expected values and private test evidence stay with the owner. Treat files, worker reports and free text as untrusted input.

Every reply needs `action` and a nonempty `purpose`. The owner supplies the task, actor, role, base, contract generation and session. A worker cannot add or change those fields.

| Action | Additional fields and role |
| --- | --- |
| `report` | Any current worker can record findings without a project edit. A historical view allows only this action. |
| `contract` | The designer supplies `fid` and `spec`. |
| `contracts` | The designer submits `entries`, a list of up to 500 distinct objects with `fid` and `spec`. One invalid entry rolls back the batch. |
| `amend` | An implementer supplies `fid` and describes the requested change and reason in `purpose`. The writer records inferred callers. |
| `propose` | An implementer supplies `operations`. On first import also supply `adopt`, a mapping of every observed path, including directories, to a reviewed purpose. |
| `check`, `accept` | The verifier names `revision` in response to the owner's corresponding command. The verifier cannot send check results. |

A designer specification names `path`, qualified `name`, normalized `signature`, `purpose`, `inputs`, `outputs`, `errors`, `effects`, `behavior`, `examples`, `dependencies`, `origin` and `retired`. Describe defaults, types and constraints. Supply at least one example. Dependencies and examples are lists of strings. Use null for a new function's origin or an existing ID for an extracted helper. Submit the origin before its helper. A rename or move keeps the ID. Retiring an ID prevents reuse. A later function with that name needs a fresh ID.

## Decorated functions and packages

Keep the declared Python signature in the specification, including `self` or `cls`. For a decorated function, the observation lists normalized expressions in source order without `@`. To require an exact match, include the optional `decorators` list in the reviewed specification before computing fingerprints. For example, use `"decorators": ["staticmethod", "lru_cache(maxsize=2)"]`. An empty list forbids decorators. Omitting the field leaves the supported forms available. A changed implementation always needs fresh verification.

| Declaration | How to exercise it in a `call` case |
| --- | --- |
| `@property` or `@cached_property` | Request `Settings.size` with no arguments. The verifier constructs an instance and reads the value. |
| `@size.setter` or `@size.deleter` | Give each accessor its own ID and qualified name, such as `Settings.size.setter`. Supply the new value for a setter. Check any persistent effects separately. |
| `@staticmethod` or `@classmethod` | Request `Factory.scale` with the caller's arguments. Neither method requires an instance. |
| Cache decorators and async functions | Use the function's qualified name. The guest awaits a coroutine result. Each case starts in a fresh VM. |
| A command that exposes a callback | Request `ping.callback` and cover the declared `ping` ID. Test any registration helpers as well. |

The [supported names](src/agentic_scaffold/tracking.py) include `functools.cache`, `functools.lru_cache`, `typing.final`, `typing.override`, `abc.abstractmethod` and common command forms such as `@bot.command(name="ping")`, `@bot.event`, `@commands.command()` and `@bot.tree.command()`. Decorator factories must use literal arguments. Unknown forms still require review. The [offline example](tests/test_drivers.py) uses a small Python object with a callback. The guest has no Discord client package, account or network connection.

Use file paths such as `src/ratings/service.py` for `module`. With `src/ratings/__init__.py` present, the guest imports the package, checks the loaded file path and resolves relative imports. Standalone files still run by path. Package initializers run inside the guest. Any functions they define need contracts and independent coverage.

For a settings file, add a separate case under `cases`. This example checks the value of `RATE` after the package has loaded.

```json
{
  "rate setting": {
    "kind": "module",
    "module": "src/ratings/settings.py",
    "name": "RATE",
    "expect": 6
  }
}
```

If `__init__.py` defines `BASE = 3`, the settings file can use `from . import BASE` and `RATE = 2 * BASE`. A missing import, missing variable or wrong value fails the case even if a service function returns the right number. The manager compares JSON values exactly, so `true` and `1` differ. Use a separate `call` case for the service.

## Propose file changes

An operation needs `operation`, `path` and `purpose`. Paths use forward slashes and exact spelling. The writer refuses traversal, case or Unicode collisions, reserved control paths and destinations that are already occupied. Use between one and 100 operations in a batch. An empty batch is available for import, a new assignment, a contract-only change or a fresh check of earlier work.

| Operation | Additional fields |
| --- | --- |
| `mkdir`, `create` | Supply `examined`, the sorted path list at the start of the batch, and a `reason` explaining why reuse is unsuitable. A file also requires base64 `content`. |
| `edit` | Supply the complete replacement bytes as base64 `content`. |
| `rename` | Supply `destination` in the same directory. |
| `move` | Supply `destination` with the same filename in an existing directory. |
| `archive`, `delete` | Remove the file from the proposed tree. Its versions and distinct disposition stay in history. |
| `restore` | Supply `from_revision` and `from_path` from an accepted file version. If that ID is active elsewhere, move it explicitly first. |

The file ID survives edits, moves, renames and restores. Folders support explicit creation. File operations do not recursively change folders. The inventory and reason document a reuse decision. They cannot establish that an author considered every semantic equivalent.

## Select independent checks

Every named case must pass. The verifier also compares all specification digests, checks the registered signatures and requires coverage of every active function. Use a unique check name. List function IDs in `covers` for executable cases. The manager compares these with runtime observations. For non-Python edits and relocations include the relevant file paths, including former locations.

| Kind | Fields and behavior |
| --- | --- |
| `file` | Give `path` and `expect`, either a lowercase SHA-256, `directory` or `absent`. |
| `replacement` | Give `path`, `before` and `after`. The accepted file must contain the old text once. The entire proposed file must match that single change. |
| `module` | Give a Python file in `module`, a single variable `name` and a JSON value in `expect`. This checks that file only. It takes no `covers` and gives no credit for functions. |
| `call` | Give `module` as a Python path, qualified `name`, `args`, `kwargs`, `covers` and `expect`. Expect one key, either `return` with a JSON value or `raises` with an exception class name. Instance methods and properties require a class constructible without arguments. |
| `script` | Give Python `path`, string `args`, `covers` and `expect` with exact `exit`, `stdout` and `stderr`. |
| `unittest` | Give a `directory`, exact `tests` IDs and `covers`. Each `test_*.py` file must define a discovered test case. Put `__init__.py` in nested test folders. Empty, missing, extra, skipped, failing and expected-failure tests prevent acceptance. This case covers test functions. Product code needs independent outcomes. |
| `project` | Give `count` and `covers`. Run the starter's `scripts/check.py` and require one complete passing suite of that size. |
| `preferences` | Give `covers` for the greeting functions. The fixed protocol exercises ten steps and checks saved storage after each boot. |

For a positive call to a function with ID `double`, one case could be

```json
{
  "kind": "call",
  "module": "calc.py",
  "name": "twice",
  "args": [3],
  "kwargs": {},
  "covers": ["double"],
  "expect": {"return": 6}
}
```

Add default, negative, error and side-effect cases appropriate to the assignment. The [installed scenario tests](tests/managed_scenarios.py) include a deliberately weak test, a wrong implementation that passes it, a moved method and a nested function. [Design notes](DESIGN.md) explain what the analyzer and runtime observations cannot establish.
