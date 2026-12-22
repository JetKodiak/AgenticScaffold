"""One SQLite database holds the content store, registry and recovery journal."""

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3

from .model import Task, digest, encode, fingerprint, require


SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE objects (hash TEXT PRIMARY KEY, content BLOB NOT NULL);
CREATE TABLE assignments (
    task TEXT PRIMARY KEY, assignment TEXT NOT NULL, policy TEXT NOT NULL,
    base INTEGER NOT NULL, reason TEXT NOT NULL, fingerprint TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE imports (
    id INTEGER PRIMARY KEY CHECK(id=1), observation TEXT NOT NULL, fingerprint TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE revisions (
    id INTEGER PRIMARY KEY, base INTEGER, generation INTEGER NOT NULL,
    actor TEXT NOT NULL, task TEXT NOT NULL, operations TEXT NOT NULL,
    tree TEXT NOT NULL, functions TEXT NOT NULL, issues TEXT NOT NULL,
    seal TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY, time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    kind TEXT NOT NULL, actor TEXT NOT NULL, revision INTEGER, detail TEXT NOT NULL
);
CREATE TABLE contracts (
    generation INTEGER PRIMARY KEY, fid TEXT NOT NULL, version INTEGER NOT NULL,
    designer TEXT NOT NULL, spec TEXT NOT NULL, task TEXT NOT NULL REFERENCES assignments(task),
    purpose TEXT NOT NULL, UNIQUE(fid, version)
);
CREATE TABLE attempts (
    token TEXT PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revisions(id),
    seal TEXT NOT NULL, verifier TEXT NOT NULL, started TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE evidence (
    id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revisions(id),
    seal TEXT NOT NULL, verifier TEXT NOT NULL, results TEXT NOT NULL,
    attempt TEXT UNIQUE NOT NULL REFERENCES attempts(token), fingerprint TEXT NOT NULL,
    time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE decisions (
    revision INTEGER PRIMARY KEY REFERENCES revisions(id),
    evidence INTEGER REFERENCES evidence(id), time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE exports (
    revision INTEGER PRIMARY KEY REFERENCES decisions(revision),
    head TEXT NOT NULL, time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Journal:
    def __init__(self, file: Path, *, create=False):
        if create:
            file.touch(mode=0o600, exist_ok=False)
        require(
            file.is_file() and not file.is_symlink() and file.stat().st_nlink == 1,
            "Expected an existing private database",
        )
        self.file = file
        self.db = sqlite3.connect(file, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA synchronous = FULL")
        self.db.execute("PRAGMA trusted_schema = OFF")
        self.db.execute("PRAGMA recursive_triggers = ON")
        if create:
            self.db.executescript(SCHEMA)
            for table in (
                "assignments",
                "imports",
                "objects",
                "revisions",
                "events",
                "contracts",
                "attempts",
                "evidence",
                "decisions",
                "exports",
            ):
                for action in ("UPDATE", "DELETE"):
                    self.db.execute(
                        f"CREATE TRIGGER immutable_{table}_{action} BEFORE {action} ON {table} "
                        "BEGIN SELECT RAISE(ABORT,'append-only record'); END"
                    )

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def close(self):
        self.db.close()

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row is not None else default

    def put(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, encode(value)))

    def event(self, kind, actor, revision=None, **detail):
        self.db.execute(
            "INSERT INTO events(kind, actor, revision, detail) VALUES (?,?,?,?)",
            (kind, actor, revision, encode(detail)),
        )

    def store(self, data: bytes) -> str:
        checksum = digest(data)
        self.db.execute("INSERT OR IGNORE INTO objects VALUES (?,?)", (checksum, data))
        require(self.content(checksum) == data, "Stored version differs")
        return checksum

    def content(self, checksum: str) -> bytes:
        row = self.db.execute("SELECT content FROM objects WHERE hash=?", (checksum,)).fetchone()
        require(row is not None and digest(row[0]) == checksum, f"Missing or damaged object {checksum}")
        return row[0]

    def snapshot(self, revision: int) -> dict:
        require(type(revision) is int and 0 <= revision < 2**63, "Invalid revision")
        row = self.db.execute("SELECT * FROM revisions WHERE id=?", (revision,)).fetchone()
        require(row is not None, "Unknown revision")
        data = dict(row)
        for field in ("operations", "tree", "functions", "issues"):
            data[field] = json.loads(data[field])
        return data

    def assignment(self, task):
        row = self.db.execute("SELECT * FROM assignments WHERE task=?", (task,)).fetchone()
        require(row is not None, "Missing assignment")
        config = Task.from_mapping(json.loads(row["assignment"]))
        policy = json.loads(row["policy"])
        require(
            row["fingerprint"]
            == fingerprint([json.loads(row["assignment"]), policy, row["base"], row["reason"]]),
            "Assignment record differs",
        )
        require(
            config.task == task and config.authority == (fingerprint(policy) if policy else ""),
            "Assignment authority differs",
        )
        return config, policy

    def imported(self):
        row = self.db.execute("SELECT * FROM imports WHERE id=1").fetchone()
        if row is None:
            return None
        observation = json.loads(row["observation"])
        require(row["fingerprint"] == fingerprint(observation), "Import fingerprint differs")
        return observation

    def contracts(self, generation=None):
        if generation is None:
            generation = self.get("generation", 0)
        result = {}
        for row in self.db.execute(
            "SELECT * FROM contracts WHERE generation<=? ORDER BY generation", (generation,)
        ):
            result[row["fid"]] = {**dict(row), "spec": json.loads(row["spec"])}
        return result

    def unfinished(self, revision):
        return [
            dict(row)
            for row in self.db.execute(
                "SELECT * FROM attempts WHERE revision=? AND token NOT IN "
                "(SELECT attempt FROM evidence WHERE revision=?) ORDER BY rowid",
                (revision, revision),
            )
        ]

    def validate_evidence(self, row):
        attempt = self.db.execute("SELECT * FROM attempts WHERE token=?", (row["attempt"],)).fetchone()
        require(
            attempt
            and all(attempt[key] == row[key] for key in ("verifier", "revision", "seal"))
            and row["fingerprint"] == fingerprint([dict(attempt), json.loads(row["results"])]),
            "Verification receipt differs",
        )

    def backup(self, destination: Path):
        destination.touch(mode=0o600, exist_ok=False)
        copy = sqlite3.connect(destination)
        try:
            self.db.backup(copy)
            require(
                copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "Backup integrity failed"
            )
            require(not copy.execute("PRAGMA foreign_key_check").fetchall(), "Backup links failed")
            for key, data in copy.execute("SELECT hash, content FROM objects"):
                require(digest(data) == key, f"Backup damaged object {key}")
        finally:
            copy.close()
