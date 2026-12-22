"""Propose a reviewed change to the companion manager instructions only."""

import base64
import json
from pathlib import Path
import sys

view = json.load(sys.stdin)
before = b"""The companion manager 0.1.0 can inspect real projects. Its controlled writer runs only in disposable demonstrations. With the executable on your path, run these commands from the root.

```sh
agentic-scaffold doctor
agentic-scaffold init
agentic-scaffold audit
agentic-scaffold resume --json
```

In this version `doctor` exits with code 2 because mandatory control is unavailable. The first `init` records an external inventory. Later runs report differences against that original inventory. The report can contain private paths and source signatures. Keep it out of Git.

"""
after = b"""The companion manager 0.2.0 can inspect this 0.1.0 starter. These commands use the owner's local copy of the manager.

```sh
manager=../AgenticScaffoldManager
"$manager/bin/agentic-scaffold" doctor
"$manager/bin/agentic-scaffold" init
"$manager/bin/agentic-scaffold" audit
"$manager/bin/agentic-scaffold" resume --json
```

In host mode, `doctor` exits with code 2. The first `init` saves an external inventory. Later runs report differences against it. Keep the report private because it can include paths and source signatures.

### Use an isolated project

On an Apple silicon Mac, the owner can run `"$manager/bin/agentic-scaffold" managed doctor` to test the separate Linux workers. The manager's owner guide explains how to import a copy into a new private directory. The starter example includes an assignment with no edit permissions. It checks all four ordinary tests and the summaries from the example command before the verifier can accept the import.

Only programs launched in those workers have the tested restrictions. Keep host tools, project history and the owner's commands outside the workers. A check in the private copy leaves this checkout unchanged.

"""
current = Path("README.md").read_bytes()
if current.count(before) == 1 and after not in current:
    updated = current.replace(before, after, 1)
    response = {
        "action": "propose",
        "purpose": "Document the separate manager upgrade.",
        "operations": [
            {
                "operation": "edit",
                "path": "README.md",
                "purpose": "Explain owner checks and the isolated worker example.",
                "content": base64.b64encode(updated).decode(),
            }
        ],
    }
else:
    response = {
        "action": "report",
        "purpose": "The old instructions differ or the update is already present. Preserve the file.",
    }
print(json.dumps(response))
