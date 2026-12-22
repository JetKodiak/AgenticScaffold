"""Common validation for the trusted service. No client-supplied identity fields."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import PurePosixPath
import unicodedata


class Rejected(Exception):
    """An invalid or unauthorized operation. The accepted snapshot is unchanged."""


def require(condition, message):
    if not condition:
        raise Rejected(message)


def encode(value) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fingerprint(value) -> str:
    return digest(encode(value).encode("ascii"))


def text(value, label):
    require(isinstance(value, str) and value.strip() and len(value) <= 4096, f"Invalid {label}")
    require(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), f"Invalid Unicode in {label}")
    return value


def exact(data, keys):
    require(isinstance(data, dict) and set(data) == set(keys.split()), f"Expected only: {keys}")


def alias(name):
    return unicodedata.normalize("NFC", name).casefold()


def path(name):
    text(name, "path")
    require(len(name.encode("utf-8")) <= 1024, "Path too long")
    require(not any(ord(c) < 32 or c in "\\:" for c in name), "Invalid path character")
    for part in name.split("/"):
        require(part not in {"", ".", ".."} and part == part.rstrip(" ."), "Unsafe relative path")
        require(len(part.encode("utf-8")) <= 255, "Name too long")
        require(alias(part) not in {".git", ".gitmodules", ".gitattributes"}, "Reserved Git path")
    return name


def parent(name):
    return str(PurePosixPath(name).parent)


OPERATIONS = frozenset({"mkdir", "create", "edit", "rename", "move", "archive", "delete", "restore"})


@dataclass(frozen=True)
class Task:
    task: str
    request: str
    designer: str
    implementers: tuple[str, ...]
    verifier: str
    editable: tuple[str, ...]
    checks: tuple[str, ...]
    operations: tuple[str, ...] = tuple(sorted(OPERATIONS))
    designable: tuple[str, ...] = ()
    authority: str = ""

    @classmethod
    def from_mapping(cls, data):
        fields = dict(data)
        for key in ("editable", "operations", "checks", "implementers", "designable"):
            if key in fields:
                require(isinstance(fields[key], (list, tuple)), f"Invalid {key}")
                fields[key] = tuple(fields[key])
        return cls(**fields)

    def __post_init__(self):
        text(self.task, "task")
        text(self.request, "request")
        names = [self.designer, self.verifier, *self.implementers]
        for identity in names:
            text(identity, "identity")
            require(
                identity == identity.strip() and alias(identity) not in {"owner", "writer", "import"},
                "Reserved or padded identity",
            )
        require(
            len({alias(name.strip()) for name in names}) == len(names),
            "Roles require distinct identities",
        )
        require(
            self.implementers and self.checks and (self.editable or self.designable),
            "Incomplete assignment",
        )
        for field in ("checks", "editable", "designable", "operations"):
            values = getattr(self, field)
            for value in values:
                text(value, field)
            require(len(set(values)) == len(values), f"Duplicate {field}")
        require(set(self.operations) <= OPERATIONS, "Unknown operation")
        for name in self.designable:
            require(path(name).endswith(".py"), "Expected Python module")
        for name in self.editable:
            parts = alias(path(name)).split("/")
            require(
                not set(parts)
                & {
                    ".github",
                    "scaffold.toml",
                    "agents.md",
                    ".env",
                    ".manager",
                    ".codex",
                    ".agents",
                    "private.sqlite3",
                    "collaboration.git",
                }
                and not any(p.startswith(".env.") and p != ".env.example" for p in parts),
                "Reserved control path",
            )

    def role(self, principal):
        if principal == self.designer:
            return "designer"
        if principal in self.implementers:
            return "implementer"
        if principal == self.verifier:
            return "verifier"
        raise Rejected("Identity has no assignment")
