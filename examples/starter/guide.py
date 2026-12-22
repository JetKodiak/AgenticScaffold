"""Propose a reviewed change to the companion manager instructions only."""

import base64
import json
from pathlib import Path
import sys

view = json.load(sys.stdin)
before = b"""For this 0.1.1 starter, use the [manager 0.2.1 branch](https://github.com/JetKodiak/AgenticScaffold/tree/manager) and follow the [installation guide](https://github.com/JetKodiak/AgenticScaffold/blob/manager/INSTALL.md). Clone it into a separate directory. The owner can inspect a checkout on macOS or Linux. Isolated workers require an Apple silicon Mac. Only programs the manager launches in those workers have the tested restrictions.

"""
after = b"""For this 0.1.1 starter, use the [manager 0.2.1 branch](https://github.com/JetKodiak/AgenticScaffold/tree/manager) and follow the [installation guide](https://github.com/JetKodiak/AgenticScaffold/blob/manager/INSTALL.md). Clone it into a separate directory. The owner can inspect a checkout on macOS or Linux. Isolated workers require an Apple silicon Mac. Only programs the manager launches in those workers have the tested restrictions.

### Check the installed manager

Run these commands from the starter root after installing the manager and its worker in the neighboring directory.

```sh
tool=../AgenticScaffoldManager/bin/agentic-scaffold
"$tool" --version
"$tool" managed doctor
```

Expect 0.2.1 and two sets of passing checks. Stop before assigning work if the worker is unavailable. The separate host command `doctor` exits with code 2 because host checkouts allow inspection only.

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
