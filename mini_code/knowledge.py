from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .tool_results import error, ok
from .workspace import Workspace


TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".rst", ".py", ".toml", ".yaml", ".yml", ".json"}


@dataclass(frozen=True)
class ParentChunk:
    path: Path
    start_line: int
    end_line: int
    text: str


@dataclass(frozen=True)
class ChildHit:
    parent: ParentChunk
    child_start_line: int
    child_text: str
    score: float


def kb_search(workspace: Workspace, args: dict) -> dict:
    query = str(args["query"]).strip()
    if not query:
        return error("query must not be empty.", "INVALID_QUERY")

    base = workspace.resolve(args.get("path") or ".")
    glob = str(args.get("glob") or "**/*")
    top_k = max(1, min(20, int(args.get("top_k") or 5)))
    parent_lines = max(20, min(200, int(args.get("parent_lines") or 80)))
    child_lines = max(3, min(40, int(args.get("child_lines") or 12)))

    if not base.exists():
        return error(f"Path does not exist: {workspace.show(base)}", "PATH_NOT_FOUND")
    if base.is_file():
        files = [base]
    else:
        files = [path for path in base.rglob(glob) if _is_text_file(path)]

    query_terms = _tokens(query)
    if not query_terms:
        return error("query did not contain searchable terms.", "INVALID_QUERY")

    hits: list[ChildHit] = []
    for file_path in files:
        if _should_skip(file_path) or not file_path.is_file() or file_path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for parent in _parent_chunks(file_path, lines, parent_lines):
            for child_start, child_text in _child_windows(parent, child_lines):
                score = _score(query_terms, child_text)
                if score > 0:
                    hits.append(ChildHit(parent=parent, child_start_line=child_start, child_text=child_text, score=score))

    hits.sort(key=lambda item: item.score, reverse=True)
    deduped = _dedupe_parent_hits(hits)[:top_k]
    results = []
    for hit in deduped:
        results.append(
            {
                "path": workspace.show(hit.parent.path),
                "score": round(hit.score, 4),
                "parent_start_line": hit.parent.start_line,
                "parent_end_line": hit.parent.end_line,
                "child_start_line": hit.child_start_line,
                "child_text": _truncate(hit.child_text, 1200),
                "parent_text": _truncate(hit.parent.text, 3000),
            }
        )

    return ok(
        f"kb_search found {len(results)} parent chunk(s) for: {query}",
        {
            "query": query,
            "strategy": "small-to-big lexical search: score child chunks, return parent context",
            "results": results,
        },
    )


def _parent_chunks(path: Path, lines: list[str], parent_lines: int) -> list[ParentChunk]:
    chunks: list[ParentChunk] = []
    for start in range(0, len(lines), parent_lines):
        segment = lines[start : start + parent_lines]
        if not any(line.strip() for line in segment):
            continue
        chunks.append(
            ParentChunk(
                path=path,
                start_line=start + 1,
                end_line=start + len(segment),
                text="\n".join(segment),
            )
        )
    return chunks


def _child_windows(parent: ParentChunk, child_lines: int) -> list[tuple[int, str]]:
    lines = parent.text.splitlines()
    if len(lines) <= child_lines:
        return [(parent.start_line, parent.text)]
    step = max(1, child_lines // 2)
    windows = []
    for start in range(0, len(lines), step):
        segment = lines[start : start + child_lines]
        if not segment:
            continue
        windows.append((parent.start_line + start, "\n".join(segment)))
        if start + child_lines >= len(lines):
            break
    return windows


def _score(query_terms: set[str], text: str) -> float:
    terms = _tokens(text)
    if not terms:
        return 0.0
    overlap = query_terms & terms
    if not overlap:
        return 0.0
    return len(overlap) / (len(query_terms) ** 0.5) + len(overlap) / (len(terms) + 1)


def _tokens(text: str) -> set[str]:
    raw = re.findall(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]", text.lower())
    return {token for token in raw if len(token.strip()) > 0}


def _dedupe_parent_hits(hits: list[ChildHit]) -> list[ChildHit]:
    seen: set[tuple[Path, int]] = set()
    result = []
    for hit in hits:
        key = (hit.parent.path, hit.parent.start_line)
        if key in seen:
            continue
        seen.add(key)
        result.append(hit)
    return result


def _is_text_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in TEXT_SUFFIXES


def _should_skip(path: Path) -> bool:
    skip_names = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv"}
    return any(part in skip_names for part in path.parts)


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}... [truncated {len(text) - max_chars} chars]"

