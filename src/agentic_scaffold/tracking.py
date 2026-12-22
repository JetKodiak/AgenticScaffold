"""Observe Python syntax without importing the inspected module."""

from __future__ import annotations

import ast
import builtins
from pathlib import PurePosixPath
import re

from .model import digest, exact, path, require, text


CONTRACT_FIELDS = (
    "path name signature purpose inputs outputs errors effects behavior "
    "examples dependencies origin retired"
)

# These names describe syntax, not the identity of a runtime object. Independent
# cases must still enter the registered body and produce the expected outcome.
METHODS = {"property", "classmethod", "staticmethod", "cached_property", "functools.cached_property"}
DIRECT = {
    "cache", "functools.cache", "final", "typing.final", "override", "typing.override",
    "abstractmethod", "abc.abstractmethod", "bot.event", "client.event",
}
FACTORIES = {
    "lru_cache", "functools.lru_cache", "bot.command", "bot.hybrid_command", "bot.listen",
    "commands.command", "commands.hybrid_command", "commands.Cog.listener",
    "app_commands.command", "bot.tree.command", "discord.app_commands.command",
    "discord.ext.commands.command",
}


def validate_fields(spec):
    if isinstance(spec, dict) and "decorators" in spec:
        exact(spec, CONTRACT_FIELDS + " decorators")
        require(isinstance(spec["decorators"], list), "Expected a list of decorator expressions")
        for expression in spec["decorators"]:
            text(expression, "decorator")
    else:
        exact(spec, CONTRACT_FIELDS)


def validate_spec(spec, assignment, contracts):
    validate_fields(spec)
    require(
        path(spec["path"]) in assignment.editable + assignment.designable
        and spec["path"].endswith(".py"),
        "Contract must target an assigned Python module",
    )
    for field in ("name", "signature", "purpose", "inputs", "outputs", "errors", "effects", "behavior"):
        text(spec[field], field)
    require(all(part.isidentifier() for part in spec["name"].split(".")), "Invalid qualified name")
    require(type(spec["retired"]) is bool, "Invalid retirement flag")
    for key in ("dependencies", "examples"):
        require(isinstance(spec[key], list), f"Invalid {key}")
        for item in spec[key]:
            text(item, key)
    require(spec["examples"], "Provide a behavioral example")
    require(
        spec["origin"] is None or text(spec["origin"], "extraction origin") in contracts,
        "Unknown extraction origin",
    )


def supported_decorator(node, method):
    if isinstance(node, ast.Call):
        if ast.unparse(node.func) not in FACTORIES or any(k.arg is None for k in node.keywords):
            return False
        try:
            for argument in [*node.args, *(k.value for k in node.keywords)]:
                ast.literal_eval(argument)
        except (TypeError, ValueError, SyntaxError):
            return False
        return True
    name = ast.unparse(node)
    return name in DIRECT or name in {"lru_cache", "functools.lru_cache"} or (
        method and name in METHODS
    )


class Definitions(ast.NodeVisitor):
    def __init__(self):
        self.scope = []
        self.function = None
        self.definitions = []
        self.issues = []
        self.imports = []
        self.classes = []

    def visit_ClassDef(self, node):
        self.scope.append(node.name)
        self.classes.append((len(self.scope), set()))
        self.generic_visit(node)
        self.classes.pop()
        self.scope.pop()

    def visit_FunctionDef(self, node):
        previous = self.function
        method = bool(self.classes and len(self.scope) == self.classes[-1][0])
        self.scope.append(node.name)
        name = ".".join(self.scope)
        runtime_name = name
        decorators = [ast.unparse(d) for d in node.decorator_list]
        for decorator, expression in zip(node.decorator_list, decorators):
            if method and expression in (f"{node.name}.setter", f"{node.name}.deleter"):
                if node.name in self.classes[-1][1] and decorator is node.decorator_list[0]:
                    name += "." + expression.split(".")[-1]
                    continue
            elif supported_decorator(decorator, method):
                if expression == "property" and decorator is node.decorator_list[0]:
                    self.classes[-1][1].add(node.name)
                continue
            self.issues.append(f"{name}: decorator @{expression} requires review")
        prefix = "async " if isinstance(node, ast.AsyncFunctionDef) else ""
        signature = f"{prefix}({ast.unparse(node.args)})"
        if node.returns is not None:
            signature += f" -> {ast.unparse(node.returns)}"
        if getattr(node, "type_params", ()):
            self.issues.append(f"{name}: generics require review")
        self.function = {
            "name": name,
            "signature": signature,
            "line": node.lineno,
            "end": node.end_lineno,
            "implementation": digest(ast.dump(node, include_attributes=False).encode()),
            "calls": [],
        }
        if decorators:
            self.function.update(
                decorators=decorators,
                runtime_line=node.decorator_list[0].lineno,
                runtime_name=runtime_name,
            )
        self.definitions.append(self.function)
        self.generic_visit(node)
        self.scope.pop()
        self.function = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.issues.append(f"Line {node.lineno}: anonymous function is outside the tracked subset")
        self.generic_visit(node)

    def visit_Import(self, node):
        self.imports.append(ast.unparse(node))

    visit_ImportFrom = visit_Import

    def visit_Call(self, node):
        call = ast.unparse(node.func)
        # compile() returns a code object. Creating one alone does not execute it.
        if call in {"exec", "eval", "__import__", "getattr", "setattr", "type.__new__"} or (
            call == "type" and len(node.args) > 1
        ):
            self.issues.append(f"Line {node.lineno}: dynamic call {call}")
        if self.function is not None:
            self.function["calls"].append(call)
        self.generic_visit(node)


def observe(name: str, content: bytes):
    """Return observations and issues. Dynamic dispatch remains uncertain."""
    suffix = PurePosixPath(name).suffix.lower()
    if suffix != ".py":
        if content.startswith((b"#!", b"\x7fELF", b"\xcf\xfa\xed\xfe")) or suffix in {
            ".js",
            ".ts",
            ".jsx",
            ".tsx",
            ".rs",
            ".go",
            ".sh",
            ".pyi",
            ".pyw",
            ".rb",
            ".swift",
            ".java",
            ".c",
            ".cpp",
            ".php",
            ".ipynb",
            ".lua",
            ".pyc",
            ".pyo",
            ".pyz",
            ".pyd",
            ".so",
            ".dylib",
            ".bash",
            ".zsh",
            ".command",
            ".mjs",
            ".cjs",
            ".cs",
            ".kt",
            ".scala",
            ".wasm",
            ".pl",
            ".ps1",
        }:
            return [], ["Unsupported source language"]
        return [], []
    if len(content) > 2_000_000:
        return [], ["Python file exceeds the analysis limit"]
    try:
        # Restrict encoding to UTF-8. Never load a codec named by an inspected file.
        source = content.decode("utf-8-sig")
        for line in source.split("\n", 2)[:2]:
            declaration = re.match(r"^[ \t\f]*#.*?coding[:=][ \t]*([-_.a-zA-Z0-9]+)", line)
            if declaration and declaration[1].lower().replace("_", "-") not in {"utf8", "utf-8"}:
                return [], ["Only UTF-8 source declarations are supported"]
        node = ast.parse(source, filename=name)
        compile(node, name, "exec", dont_inherit=True)
        visitor = Definitions()
        visitor.visit(node)
    except (ValueError, SyntaxError, UnicodeError, RecursionError, OverflowError) as exc:
        return [], [f"Analysis failed: {type(exc).__name__} at line {getattr(exc, 'lineno', '?')}"]
    seen = set()
    for item in visitor.definitions:
        key = item["name"]
        if key in seen:
            visitor.issues.append(f"Ambiguous definition: {key}")
        seen.add(key)
        item.update(path=name, imports=visitor.imports)
    return visitor.definitions, visitor.issues


def relationships(functions):
    """Infer only local lexical calls. Never use this as a runtime coverage claim."""
    index = {(item["path"], item["name"]): item for item in functions}
    for item in functions:
        item.update(callers=[], inferred=[], unresolved=[])
    for item in functions:
        for call in sorted(set(item["calls"])):
            scope = item["name"].split(".")
            if call.startswith("self."):
                choices = [".".join([*scope[:-1], call[5:]])]
            elif call.isidentifier():
                choices = [".".join([*scope[:n], call]) for n in range(len(scope), -1, -1)]
            else:
                choices = []
            targets = [index[item["path"], name] for name in choices if (item["path"], name) in index]
            if len(targets) == 1:
                target = targets[0]
                item["inferred"].append(target["name"])
                target["callers"].append(item["name"])
            elif len(targets) > 1 or call not in vars(builtins):
                item["unresolved"].append(call)


def inspect_tree(tree, read, contracts):
    active = {}
    functions, issues = [], []
    for fid, row in contracts.items():
        spec = row["spec"]
        if not spec["retired"]:
            active[spec["path"], spec["name"]] = (fid, row)
    matched = set()
    for name, entry in sorted(tree.items()):
        if entry["kind"] != "file":
            continue
        observed, problems = observe(name, read(entry["hash"]))
        issues.extend(f"{name}: {issue}" for issue in problems)
        for item in observed:
            label = f"{name}:{item['name']}"
            item.update(file_id=entry["id"], file_revision=entry["version"], actor=entry["actor"])
            record = active.get((name, item["name"]))
            if record is None:
                issues.append(f"{label}: missing contract")
            else:
                fid, row = record
                item.update(fid=fid, contract_revision=row["version"])
                matched.add(fid)
                if item["signature"] != row["spec"]["signature"]:
                    issues.append(f"{label}: signature mismatch")
                pinned = row["spec"].get("decorators")
                if pinned is not None and item.get("decorators", []) != pinned:
                    issues.append(f"{label}: decorator mismatch")
                if entry["actor"] == row["designer"]:
                    issues.append(f"{label}: author also designed the contract")
            functions.append(item)
    for fid, _row in active.values():
        if fid not in matched:
            issues.append(f"{fid}: missing implementation or retirement")
    relationships(functions)
    return functions, issues
