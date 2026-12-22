"""Export into the private workspace, never into the original Git checkout."""

import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import uuid

from .model import Rejected, digest, path, require


def materialize(journal, tree, destination):
    """Build a new tree exclusively. Never clean or overwrite an old export."""
    destination.mkdir(mode=0o700)
    for name, record in sorted(tree.items()):
        target = destination / path(name)
        if record["kind"] == "directory":
            target.mkdir(mode=0o700)
        else:
            with target.open("xb") as out:
                out.write(journal.content(record["hash"]))
                out.flush()
                os.fsync(out.fileno())


def compare(root: Path, tree: dict) -> list[str]:
    if root.is_symlink() or not root.is_dir():
        return ["Missing or unsafe export"]
    pending = set(tree)
    issues = []
    folders = [root]
    while folders:
        for child in sorted(folders.pop().iterdir()):
            name = child.relative_to(root).as_posix()
            info = child.lstat()
            if name not in pending:
                issues.append(f"Unexpected path: {name}")
                continue
            pending.remove(name)
            record = tree[name]
            if stat.S_ISDIR(info.st_mode) and record["kind"] == "directory":
                folders.append(child)
            elif stat.S_ISREG(info.st_mode) and record["kind"] == "file" and info.st_nlink == 1:
                if digest(child.read_bytes()) != record["hash"]:
                    issues.append(f"Changed file: {name}")
            else:
                issues.append(f"Unsafe or changed file type: {name}")
    return issues + [f"Missing path: {name}" for name in sorted(pending)]


class Publication:
    def __init__(self, base, journal):
        self.base = base
        self.journal = journal
        self.repo = base / "collaboration.git"
        self.work = base / "exports"

    def git(self, *args, data=b"", missing=False, timestamp=None):
        git = shutil.which("git", path="/usr/bin:/bin")
        require(git, "Git unavailable")
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.base),
            "LC_ALL": "C",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ALLOW_PROTOCOL": "file",
            "GIT_AUTHOR_NAME": "Manager",
            "GIT_AUTHOR_EMAIL": "manager@example.invalid",
            "GIT_COMMITTER_NAME": "Manager",
            "GIT_COMMITTER_EMAIL": "manager@example.invalid",
            "GIT_AUTHOR_DATE": timestamp or "2001-01-01T00:00:00Z",
            "GIT_COMMITTER_DATE": timestamp or "2001-01-01T00:00:00Z",
        }
        result = subprocess.run(
            [git, "-c", f"core.hooksPath={os.devnull}", "--git-dir", str(self.repo), *args],
            env=env,
            cwd=self.base,
            input=data,
            capture_output=True,
            timeout=30,
        )
        if result.returncode:
            if missing and result.returncode == 1:
                return None
            raise Rejected(f"Git {args[0]} failed: {result.stderr.decode(errors='replace')[:200]}")
        return result.stdout.decode().strip()

    def initialize(self):
        self.work.mkdir(mode=0o700)
        self.git("init", "--bare", "--quiet", "--template=", "--initial-branch=main")

    def head(self):
        return self.git("rev-parse", "--verify", "--quiet", "refs/heads/main", missing=True)

    def worktree(self, version):
        return self.work / str(version)

    def _preserve_staging(self):
        # Called under the writer lock. After a killed process the database
        # cannot tell whether its staging directory held the entire candidate.
        recovery = self.base / "interrupted"
        for abandoned in self.work.glob("pending-*"):
            require(abandoned.is_dir() and not abandoned.is_symlink(), "Unexpected staging entry")
            recovery.mkdir(mode=0o700, exist_ok=True)
            require(not recovery.is_symlink(), "Unexpected recovery location")
            abandoned.rename(recovery / uuid.uuid4().hex)
        if recovery.exists():
            preserved = sorted(item.name for item in recovery.iterdir())
            if preserved != self.journal.get("preserved", []):
                self.journal.event("preserved interrupted staging", "writer", locations=preserved)
                self.journal.put("preserved", preserved)

    def commit(self, revision, tree, previous):
        folders = {"": []}
        for name, record in sorted(tree.items()):
            directory, _, leaf = path(name).rpartition("/")
            if record["kind"] == "directory":
                folders[name] = []
            else:
                blob = self.git(
                    "hash-object", "-w", "--stdin", data=self.journal.content(record["hash"])
                )
                folders[directory].append(f"100644 blob {blob}\t{leaf}\0")
        for folder in sorted(folders, reverse=True):
            oid = self.git("mktree", "-z", data="".join(folders[folder]).encode())
            if folder:
                directory, _, leaf = folder.rpartition("/")
                folders[directory].append(f"040000 tree {oid}\t{leaf}\0")
        parents = ["-p", previous] if previous else []
        timestamp = self.journal.snapshot(revision)["created"].replace(" ", "T") + "Z"
        return self.git(
            "commit-tree", oid, *parents, "-m", f"Project revision {revision}", timestamp=timestamp
        )

    def audit(self):
        exported = self.journal.get("exported")
        issues = []
        if any(self.work.glob("pending-*")):
            issues.append("Unfinished staging directory awaits recovery")
        if exported is not None:
            row = self.journal.db.execute(
                "SELECT head FROM exports WHERE revision=?", (exported,)
            ).fetchone()
            if not row or row[0] != self.head():
                issues.append("Git reference differs from the published version")
            tree = self.journal.snapshot(exported)["tree"]
            issues.extend(compare(self.worktree(exported), tree))
        if exported != self.journal.get("accepted"):
            issues.append("Accepted revision awaits export")
        return issues

    def publish(self, checkpoint):
        journal = self.journal
        # Serialize exports with all other mutations. Filesystem writes can
        # survive rollback, so each step also recognizes its own prior result.
        with journal.transaction():
            self._preserve_staging()
            revision = journal.get("accepted")
            previous = journal.get("exported")
            if previous == revision:
                require(
                    not self.audit(), "Existing checkout or Git history differs. Preserve for review."
                )
                return revision
            expected = None
            if previous is not None:
                findings = compare(self.worktree(previous), journal.snapshot(previous)["tree"])
                require(not findings, f"Previous working copy changed: {findings}")
                expected = journal.db.execute(
                    "SELECT head FROM exports WHERE revision=?", (previous,)
                ).fetchone()[0]
            tree = journal.snapshot(revision)["tree"]
            target = self.worktree(revision)
            if not target.exists() and not target.is_symlink():
                with tempfile.TemporaryDirectory(dir=self.work, prefix="pending-") as tmp:
                    staging = Path(tmp) / "new"
                    materialize(journal, tree, staging)
                    checkpoint("staged")
                    staging.rename(target)
            checkpoint("checkout")
            findings = compare(target, tree)
            require(not findings, f"Unexplained export contents: {findings}")
            head = self.commit(revision, tree, expected)
            if self.head() != head:
                self.git("update-ref", "refs/heads/main", head, expected or "0" * len(head))
            checkpoint("git")
            require(self.head() == head and not compare(target, tree), "Export verification failed")
            journal.db.execute("INSERT INTO exports(revision,head) VALUES (?,?)", (revision, head))
            journal.put("exported", revision)
            journal.event("exported", "writer", revision, git=head)
            checkpoint("export_record")
        checkpoint("synchronized")
        return revision
