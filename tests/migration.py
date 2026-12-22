"""Reopen an earlier manager's inspection baseline after a 0.3.0 inspection."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def inventory(project):
    return {
        item.relative_to(project).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in project.rglob("*")
        if item.is_file()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("template", type=Path)
    args = parser.parse_args()
    old, new, source = (p.resolve(strict=True) for p in (args.previous, args.current, args.template))
    with tempfile.TemporaryDirectory(prefix="manager-upgrade-") as tmp:
        root = Path(tmp).resolve()
        location = root / "custom project"
        shutil.copytree(source, location, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__"))
        with (location / "scaffold.toml").open("a") as config:
            config.write('\n[local]\nunits = "metric"\n')
        notes = location / "docs/project.md"
        notes.write_text("Local project instructions.\n")
        before = inventory(location)
        owner = root / "registry"
        environment = {"HOME": str(root), "PATH": "/usr/bin:/bin"}

        def inspect(tool, verb, state=owner, code=0):
            child = subprocess.run(
                [tool, verb, "--project", location, "--state-home", state, "--json"],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
                timeout=20,
            )
            if child.returncode != code:
                raise ValueError((verb, child.returncode, child.stderr[:400]))
            return json.loads(child.stdout)

        for tool, allowed in ((old, {"0.1.0", "0.2.0", "0.2.1"}), (new, {"0.3.0"})):
            version = subprocess.check_output(
                [tool, "--version"], cwd=root, env=environment, text=True, timeout=15
            ).strip()
            if version not in allowed:
                raise ValueError(f"Expected one of {sorted(allowed)}, found {version}")
        baseline = inspect(old, "init")
        copy = root / "untouched"
        shutil.copytree(owner, copy)
        for report in (
            inspect(new, "init"),
            inspect(new, "audit"),
            inspect(old, "resume"),
            inspect(old, "status", state=copy),
        ):
            for field in (
                "project_id",
                "baseline",
                "observed",
                "unknown_purposes",
                "missing_contracts",
            ):
                if report[field] != baseline[field]:
                    raise ValueError(f"Migration changed {field}")
        if before != inventory(location):
            raise ValueError("The manager edited the customized starter")
        notes.write_text("Local project instructions.\nA later owner change.\n")
        changed = inventory(location)
        for tool in (new, old):
            findings = inspect(tool, "audit", code=1)["discrepancies"]
            if "Modified: docs/project.md" not in findings or changed != inventory(location):
                raise ValueError("Lost a discrepancy during rollback")
        print(
            "Both managers retained the original inventory and all custom files. Both detected the later edit."
        )


if __name__ == "__main__":
    main()
