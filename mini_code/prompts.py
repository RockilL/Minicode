from __future__ import annotations

from .workspace import Workspace


PROJECT_INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md", ".minicode.md")


def build_system_prompt(workspace: Workspace, runtime_context: str = "") -> str:
    instructions = load_project_instructions(workspace)
    parts = [
        "You are MiniCode, a small coding agent running inside a local workspace.",
        "",
        "Architecture concept: foundation primitives, a ReAct agent loop, and a coding-agent layer are kept separate.",
        "",
        "Operate like a careful senior engineer:",
        "- Inspect files before editing them.",
        "- Prefer list_files or glob_search to discover paths.",
        "- Prefer search to locate relevant content.",
        "- Read a file before editing it.",
        "- Keep changes focused on the user's task.",
        "- Use tools for filesystem or shell facts instead of guessing.",
        "- Explain important results concisely.",
        "- All paths are relative to the configured workspace unless absolute paths are explicitly needed.",
        "- Use todo_write for complex work with three or more meaningful steps.",
        "- Use kb_search for document-heavy questions; it returns parent context from child matches.",
        "- Treat route_decision as a hint, not a command; override it when evidence says so.",
        "",
        "Tool policy:",
        "- read/list/search tools are safe and can be used freely.",
        "- write/edit/shell tools may require approval from the harness.",
        "- Approval is represented as a structured approval_card so CLI, TUI, or web clients can render the same risk review.",
        "- If a tool fails, use the error to recover instead of repeating the same call.",
        "",
        "RAGENT-v3 inspired design rules:",
        "- Route first, then execute the smallest useful path.",
        "- Keep evidence attached to source paths and line ranges.",
        "- Prefer structured results and traceable steps over opaque answers.",
        "- For risky execution, use approval and bounded commands.",
    ]
    if instructions:
        parts.extend(
            [
                "",
                "Project instructions discovered in the workspace:",
                instructions,
            ]
        )
    if runtime_context.strip():
        parts.extend(["", "Runtime context:", runtime_context.strip()])
    return "\n".join(parts)


def load_project_instructions(workspace: Workspace) -> str:
    chunks: list[str] = []
    for name in PROJECT_INSTRUCTION_FILES:
        path = workspace.root / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if text:
            chunks.append(f"--- {name} ---\n{text[:6000]}")
    return "\n\n".join(chunks)
