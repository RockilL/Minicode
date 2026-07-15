from __future__ import annotations

import fnmatch
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .a2a import a2a_delegate, agent_card, recursive_delegate
from .knowledge import kb_search
from .skills import SkillCatalog
from .todos import TodoStore
from .tool_results import error, ok
from .workspace import Workspace


ToolHandler = Callable[[dict], dict]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict
    handler: ToolHandler
    needs_approval: bool = False

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class ToolRegistry:
    def __init__(
        self,
        tools: list[Tool],
        context_providers: list[Callable[[], str]] | None = None,
    ) -> None:
        self._tools: dict[str, Tool] = {}
        self._context_providers = context_providers or []
        self.register_many(tools)

    @classmethod
    def default(
        cls,
        workspace: Workspace,
        skill_dirs: list[str | Path] | None = None,
    ) -> "ToolRegistry":
        skill_catalog = SkillCatalog.discover(workspace, skill_dirs)
        todo_store = TodoStore()
        return cls(
            [
                Tool(
                    name="file_info",
                    description="Return metadata for a file or directory in the workspace.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                        },
                        "required": ["path"],
                    },
                    handler=lambda args: file_info(workspace, args),
                ),
                Tool(
                    name="agent_card",
                    description="Return MiniCode's A2A-style capability card for external orchestration.",
                    input_schema={
                        "type": "object",
                        "properties": {},
                    },
                    handler=lambda args: agent_card(workspace, args),
                ),
                Tool(
                    name="a2a_delegate",
                    description=(
                        "Create a mini-A2A task delegation envelope for routing work to a specialist "
                        "agent role such as coding, knowledge, analysis, or reviewer."
                    ),
                    input_schema={
                        "type": "object",
                        "properties": {
                            "task": {"type": "string"},
                            "target_agent": {
                                "type": "string",
                                "enum": ["coding", "knowledge", "analysis", "reviewer"],
                            },
                            "artifacts": {
                                "type": "array",
                                "items": {"type": "string"},
                                "default": [],
                            },
                        },
                        "required": ["task"],
                    },
                    handler=lambda args: a2a_delegate(workspace, args),
                ),
                Tool(
                    name="recursive_delegate",
                    description=(
                        "Create a Recursive Agent Harness plan: split a complex task into specialist "
                        "coding, knowledge, analysis, and reviewer envelopes with dependencies and parallel layers."
                    ),
                    input_schema={
                        "type": "object",
                        "properties": {
                            "task": {"type": "string"},
                            "artifacts": {
                                "type": "array",
                                "items": {"type": "string"},
                                "default": [],
                            },
                            "max_subtasks": {"type": "integer", "default": 4},
                            "include_reviewer": {"type": "boolean", "default": True},
                        },
                        "required": ["task"],
                    },
                    handler=lambda args: recursive_delegate(workspace, args),
                ),
                Tool(
                    name="list_files",
                    description="List files and directories inside the workspace.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "default": "."},
                            "pattern": {"type": "string", "default": "*"},
                            "recursive": {"type": "boolean", "default": False},
                            "max_entries": {"type": "integer", "default": 200},
                        },
                    },
                    handler=lambda args: list_files(workspace, args),
                ),
                Tool(
                    name="glob_search",
                    description="Find files matching a glob pattern inside the workspace.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "default": "."},
                            "pattern": {"type": "string"},
                            "max_matches": {"type": "integer", "default": 200},
                        },
                        "required": ["pattern"],
                    },
                    handler=lambda args: glob_search(workspace, args),
                ),
                Tool(
                    name="read_file",
                    description="Read a UTF-8 text file from the workspace.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "start_line": {"type": "integer", "default": 1},
                            "max_lines": {"type": "integer", "default": 200},
                        },
                        "required": ["path"],
                    },
                    handler=lambda args: read_file(workspace, args),
                ),
                Tool(
                    name="search",
                    description="Search text files inside the workspace for a query.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                            "path": {"type": "string", "default": "."},
                            "glob": {"type": "string", "default": "*"},
                            "max_matches": {"type": "integer", "default": 100},
                        },
                        "required": ["query"],
                    },
                    handler=lambda args: search(workspace, args),
                ),
                Tool(
                    name="kb_search",
                    description=(
                        "Search local text/markdown/code documents with a Small-to-Big strategy: "
                        "score child chunks, then return parent context for synthesis."
                    ),
                    input_schema={
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                            "path": {"type": "string", "default": "."},
                            "glob": {"type": "string", "default": "**/*"},
                            "top_k": {"type": "integer", "default": 5},
                            "parent_lines": {"type": "integer", "default": 80},
                            "child_lines": {"type": "integer", "default": 12},
                        },
                        "required": ["query"],
                    },
                    handler=lambda args: kb_search(workspace, args),
                ),
                Tool(
                    name="write_file",
                    description="Create or replace a UTF-8 text file in the workspace.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "content": {"type": "string"},
                        },
                        "required": ["path", "content"],
                    },
                    handler=lambda args: write_file(workspace, args),
                    needs_approval=True,
                ),
                Tool(
                    name="edit_file",
                    description="Edit a file by replacing exact old_text with new_text.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "old_text": {"type": "string"},
                            "new_text": {"type": "string"},
                            "expected_replacements": {
                                "type": "integer",
                                "default": 1,
                            },
                        },
                        "required": ["path", "old_text", "new_text"],
                    },
                    handler=lambda args: edit_file(workspace, args),
                    needs_approval=True,
                ),
                Tool(
                    name="run_shell",
                    description="Run a shell command in the workspace and return output.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "command": {"type": "string"},
                            "timeout_seconds": {"type": "integer", "default": 30},
                        },
                        "required": ["command"],
                    },
                    handler=lambda args: run_shell(workspace, args),
                    needs_approval=True,
                ),
                Tool(
                    name="todo_write",
                    description="Create or update a session todo list for multi-step work.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "todos": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "id": {"type": "string"},
                                        "content": {"type": "string"},
                                        "status": {
                                            "type": "string",
                                            "enum": [
                                                "pending",
                                                "in_progress",
                                                "completed",
                                                "cancelled",
                                            ],
                                        },
                                    },
                                    "required": ["id", "content", "status"],
                                },
                            },
                            "merge": {"type": "boolean", "default": False},
                        },
                        "required": ["todos"],
                    },
                    handler=todo_store.write,
                ),
                Tool(
                    name="read_skill",
                    description="Read one discovered skill's SKILL.md by name or exact path.",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "path": {"type": "string"},
                        },
                    },
                    handler=skill_catalog.read,
                ),
            ],
            context_providers=[skill_catalog.prompt_block, todo_store.prompt_block],
        )

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def register_many(self, tools: list[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self) -> list[dict]:
        return [tool.schema() for tool in self._tools.values()]

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise KeyError(f"Unknown tool: {name}") from exc

    def execute(self, name: str, args: dict) -> dict:
        try:
            tool = self.get(name)
            return tool.handler(args)
        except Exception as exc:  # Tool errors should return to the model.
            return error(str(exc), "TOOL_EXCEPTION", {"tool": name})

    def prompt_context(self) -> str:
        blocks = [provider().strip() for provider in self._context_providers]
        return "\n\n".join(block for block in blocks if block)


def list_files(workspace: Workspace, args: dict) -> dict:
    base = workspace.resolve(args.get("path") or ".")
    pattern = str(args.get("pattern") or "*")
    recursive = bool(args.get("recursive", False))
    max_entries = int(args.get("max_entries") or 200)

    if not base.exists():
        return error(f"Path does not exist: {workspace.show(base)}", "PATH_NOT_FOUND")

    iterator = base.rglob("*") if recursive else base.iterdir()
    entries = []
    skipped = 0
    for path in iterator:
        if _should_skip(path):
            if path.is_dir():
                skipped += 1
            continue
        if not fnmatch.fnmatch(path.name, pattern):
            continue
        entries.append(
            {
                "path": workspace.show(path),
                "type": "dir" if path.is_dir() else "file",
                "size": path.stat().st_size if path.is_file() else None,
            }
        )
        if len(entries) >= max_entries:
            break
    return ok(
        f"Listed {len(entries)} entries under {workspace.show(base) or '.'}.",
        {"entries": entries, "skipped": skipped},
    )


def file_info(workspace: Workspace, args: dict) -> dict:
    path = workspace.resolve(str(args["path"]))
    if not path.exists():
        return error(f"Path does not exist: {workspace.show(path)}", "PATH_NOT_FOUND")
    stat = path.stat()
    kind = "directory" if path.is_dir() else "file" if path.is_file() else "other"
    return ok(
        f"Inspected {kind}: {workspace.show(path)}.",
        {
            "path": workspace.show(path),
            "kind": kind,
            "size": stat.st_size,
            "modified_time": stat.st_mtime,
        },
    )


def glob_search(workspace: Workspace, args: dict) -> dict:
    base = workspace.resolve(args.get("path") or ".")
    pattern = str(args["pattern"])
    max_matches = max(1, int(args.get("max_matches") or 200))
    if not base.is_dir():
        return error(f"Not a directory: {workspace.show(base)}", "INVALID_DIRECTORY")

    matches = []
    for path in base.rglob(pattern):
        if _should_skip(path):
            continue
        matches.append(
            {
                "path": workspace.show(path),
                "type": "dir" if path.is_dir() else "file",
            }
        )
        if len(matches) >= max_matches:
            break

    return ok(
        f"Found {len(matches)} paths matching {pattern}.",
        {"base": workspace.show(base), "pattern": pattern, "matches": matches},
    )


def read_file(workspace: Workspace, args: dict) -> dict:
    path = workspace.resolve(str(args["path"]))
    start_line = max(1, int(args.get("start_line") or 1))
    max_lines = max(1, int(args.get("max_lines") or 200))
    if not path.is_file():
        return error(f"Not a file: {workspace.show(path)}", "FILE_NOT_FOUND")
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    selected = lines[start_line - 1 : start_line - 1 + max_lines]
    numbered = [
        {"line": start_line + index, "text": line}
        for index, line in enumerate(selected)
    ]
    return ok(
        f"Read {len(numbered)} lines from {workspace.show(path)}.",
        {
            "path": workspace.show(path),
            "start_line": start_line,
            "line_count": len(lines),
            "lines": numbered,
        },
    )


def search(workspace: Workspace, args: dict) -> dict:
    query = str(args["query"])
    base = workspace.resolve(args.get("path") or ".")
    glob = str(args.get("glob") or "*")
    max_matches = max(1, int(args.get("max_matches") or 100))
    matches = []
    if not base.is_dir():
        return error(f"Not a directory: {workspace.show(base)}", "INVALID_DIRECTORY")

    for path in base.rglob(glob):
        if len(matches) >= max_matches:
            break
        if _should_skip(path) or not path.is_file() or _looks_binary(path):
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line_number, line in enumerate(lines, start=1):
            if query.lower() in line.lower():
                matches.append(
                    {
                        "path": workspace.show(path),
                        "line": line_number,
                        "text": line[:500],
                    }
                )
                if len(matches) >= max_matches:
                    break

    return ok(
        f"Found {len(matches)} matches for {query}.",
        {"query": query, "matches": matches},
    )


def write_file(workspace: Workspace, args: dict) -> dict:
    path = workspace.resolve(str(args["path"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    content = str(args["content"])
    path.write_text(content, encoding="utf-8", newline="\n")
    return ok(
        f"Wrote {workspace.show(path)}.",
        {"path": workspace.show(path), "bytes": len(content.encode("utf-8"))},
    )


def edit_file(workspace: Workspace, args: dict) -> dict:
    path = workspace.resolve(str(args["path"]))
    old_text = str(args["old_text"])
    new_text = str(args["new_text"])
    expected = int(args.get("expected_replacements") or 1)

    if not path.is_file():
        return error(f"Not a file: {workspace.show(path)}", "FILE_NOT_FOUND")
    text = path.read_text(encoding="utf-8", errors="replace")
    count = text.count(old_text)
    if count != expected:
        return error(
            f"Expected {expected} replacements, found {count}.",
            "REPLACEMENT_COUNT_MISMATCH",
            {"path": workspace.show(path), "found": count, "expected": expected},
        )
    path.write_text(text.replace(old_text, new_text, expected), encoding="utf-8", newline="\n")
    return ok(
        f"Edited {workspace.show(path)} with {count} replacement(s).",
        {"path": workspace.show(path), "replacements": count},
    )


def run_shell(workspace: Workspace, args: dict) -> dict:
    command = str(args["command"])
    timeout_seconds = max(1, min(300, int(args.get("timeout_seconds") or 30)))
    blocked = _blocked_command_reason(command)
    if blocked:
        return error(blocked, "COMMAND_BLOCKED", {"command": command})

    try:
        completed = subprocess.run(
            command,
            cwd=workspace.root,
            shell=True,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        return error(
            f"Command timed out after {timeout_seconds} seconds.",
            "COMMAND_TIMEOUT",
            {"command": command},
        )

    data = {
        "command": command,
        "exit_code": completed.returncode,
        "stdout": completed.stdout[-12000:],
        "stderr": completed.stderr[-12000:],
    }
    if completed.returncode != 0:
        return error(
            f"Command exited with code {completed.returncode}.",
            "COMMAND_FAILED",
            data,
        )
    return ok("Command completed successfully.", data)


def _should_skip(path: Path) -> bool:
    skip_names = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv"}
    return any(part in skip_names for part in path.parts)


def _looks_binary(path: Path) -> bool:
    try:
        sample = path.read_bytes()[:2048]
    except OSError:
        return True
    return b"\0" in sample


def _blocked_command_reason(command: str) -> str | None:
    lowered = command.lower()
    blocked_fragments = [
        "git reset --hard",
        "git clean -fd",
        "remove-item -recurse -force",
        "rm -rf /",
        "format ",
    ]
    for fragment in blocked_fragments:
        if fragment in lowered:
            return f"Command blocked by safety policy: {fragment}"
    return None
