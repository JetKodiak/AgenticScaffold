# Repair a failed save with a local coding agent

This trial gives a local model one job. Fix `greetings.py` so an administrator's preference survives a restart without changing another server's setting. The model can submit one proposed file or report a finding. The owner requests verification and decides whether to accept the exact revision.

## Before starting

[Build the command and the worker](README.md#build-the-isolated-worker) on an Apple silicon Mac. Run `./bin/agentic-scaffold managed doctor`. Stop if the worker is unavailable or either set of access checks fails.

Use an owner-operated Ollama server at `127.0.0.1:11434`. The [example policy](examples/greetings/agent-policy.json) pins the local `qwen3.5:9b` tag to the full digest `d63f830f28d515fefea546f213fca7a75e9dd5176ef51a6deabc952d1c99a911`. Inspect the server's [installed model list](https://docs.ollama.com/api/tags) before sending code.

```sh
curl --noproxy '*' --fail --silent http://127.0.0.1:11434/api/tags | python3 -m json.tool
```

The manager never downloads a model. For another local build, review its origin and digest, make a private copy of the greetings example and set `workers.coder.agent.model` and `workers.coder.agent.digest` in the copied policy before creating a project. Keep the worker files alongside it. A different model can produce different code or fail the trial.

## Run the assignment

Run these steps in the manager directory. Use an empty, disposable project. The designer submits the two approved contracts. The scripted builder deliberately returns `saved` without writing the value.

```sh
tool=./bin/agentic-scaffold
trial=$(mktemp -d /private/tmp/agentic-local.XXXXXX)
project="$trial/greetings"
"$tool" managed create "$project" --policy examples/greetings/agent-policy.json
"$tool" managed run "$project" designer
"$tool" managed run "$project" builder --input examples/greetings/fault.json
"$tool" managed check "$project" 1
```

Expect exit code 1. Inspect the failed storage and reload steps. An attempt to accept revision 1 must also exit with code 1. Resume reads the saved state. The successor reproduces the failed save in a separate VM.

```sh
"$tool" managed accept "$project" 1
"$tool" managed resume "$project"
"$tool" managed run "$project" successor --revision 1
"$tool" managed code "$project" coder --repair 1
```

The last command starts a fresh model request. Look for `action` equal to `propose` and `result` equal to `2`. If the model reports a problem or the command fails, inspect `managed status` and stop. No proposal has passed verification at this point.

```sh
"$tool" managed show "$project" 2
"$tool" managed check "$project" 2
```

Review the full diff, function records and ten storage checks. In the final reload A should be enabled and B disabled. Run the next commands only if you approve this revision and all checks passed.

```sh
"$tool" managed accept "$project" 2
"$tool" managed code "$project" coder
"$tool" managed audit "$project"
```

The next model session should report that the assignment is satisfied. The writer must leave both accepted and exported revisions at 2. Inspect `"$project/exports/2/greetings.py"` as text. Keep private reports and the project directory outside public Git history.

## What the model receives

The [owner command](src/agentic_scaffold/coding.py) checks the assignment and contracts against the enrolled policy. It builds a new input with the request, assigned path, approved active specifications for that file, its accepted source or `null`, and whether the assignment already passed. A repair adds the selected revision, its failed source and any failed public preference step names. It requires a completed independent failure for one current change to the assigned file.

The [client](src/agentic_scaffold/local_model.py) starts one [chat request](https://docs.ollama.com/api/chat) with no tool definitions or prior conversation. It sends no other file, project inventory, expected result, verifier output, private journal or owner command. Review the request, contracts and assigned source for sensitive information before enrollment. The UTF-8 source limit is 8 KiB per file. The encoded assignment must fit 12 KiB. Larger projects need a different assignment or client.

Only the four JSON fields `action`, `path`, `purpose` and `source` are allowed. A report must have empty source. A proposal must target the enrolled file. The [VM adapter](examples/greetings/code.py) receives the validated reply and a list of existing paths to distinguish creation from editing. It receives no mounted project files. The manager checks that the operation, destination and bytes still match the reply. The writer rechecks the task, base and contract generation before recording anything.

The model server runs on the host and must be trusted. The client uses a fixed loopback address, ignores proxies and refuses redirects. It checks the installed tag and digest before and after the request and refuses entries marked remote. These checks cannot authenticate a compromised local server. No host shell, credential or general file tool is available through the model protocol. The guest restrictions apply to the adapter and to the isolated verification runs. The designer and verifier are scripted programs in this trial.

## Repeat the live test

```sh
python3 -I -B tests/live_agent.py
```

The [opt-in test](tests/live_agent.py) creates and removes a temporary project. It accepts a checked revision only in that project. It adds a temporary adapter that tries to redirect a proposal to `other.py`. It also starts a second repair before accepting the checked revision and requires the late response to fail. A last session must leave the accepted file unchanged. The test checks four real model responses. It does not run in hosted CI.

The [portable session tests](tests/test_coding.py) and [protocol tests](tests/test_local_model.py) use simulated replies for failures such as a connection loss, a changed model digest, an out-of-scope model response or a new assignment during generation. See the [verification record](VERIFICATION.md) for the tested versions and results.
