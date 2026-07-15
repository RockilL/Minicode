from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


def ok(summary: str, data: Any | None = None) -> dict:
    result: dict[str, Any] = {"ok": True, "summary": summary}
    if data is not None:
        result["data"] = data
    return result


def error(summary: str, code: str | None = None, details: dict | None = None) -> dict:
    result: dict[str, Any] = {"ok": False, "summary": summary, "error": summary}
    if code:
        result["code"] = code
    if details:
        result["details"] = details
    return result


@dataclass(frozen=True)
class ToolResultPolicy:
    include_data: bool = True
    max_chars: int = 6000


DEFAULT_POLICY = ToolResultPolicy()


TOOL_POLICIES: dict[str, ToolResultPolicy] = {
    "file_info": ToolResultPolicy(include_data=True, max_chars=2000),
    "list_files": ToolResultPolicy(include_data=True, max_chars=6000),
    "glob_search": ToolResultPolicy(include_data=True, max_chars=6000),
    "search": ToolResultPolicy(include_data=True, max_chars=9000),
    "kb_search": ToolResultPolicy(include_data=True, max_chars=14000),
    "read_file": ToolResultPolicy(include_data=True, max_chars=12000),
    "read_skill": ToolResultPolicy(include_data=True, max_chars=12000),
    "todo_write": ToolResultPolicy(include_data=False, max_chars=1500),
    "recursive_delegate": ToolResultPolicy(include_data=True, max_chars=12000),
    "run_shell": ToolResultPolicy(include_data=True, max_chars=12000),
}


def format_tool_result_for_model(tool_name: str, result: dict) -> str:
    policy = TOOL_POLICIES.get(tool_name, DEFAULT_POLICY)
    normalized = _normalize(result)

    payload: dict[str, Any] = {
        "ok": normalized["ok"],
        "summary": normalized["summary"],
    }
    if normalized["ok"] and policy.include_data and "data" in normalized:
        payload["data"] = normalized["data"]
    if not normalized["ok"]:
        payload["error"] = normalized.get("error", normalized["summary"])
        if normalized.get("code"):
            payload["code"] = normalized["code"]
        if normalized.get("details"):
            payload["details"] = normalized["details"]

    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    if len(serialized) <= policy.max_chars:
        return serialized

    fallback = {"ok": payload["ok"], "summary": _truncate(payload["summary"], 700)}
    if not payload["ok"]:
        fallback["error"] = _truncate(str(payload.get("error", "")), 700)
        if "code" in payload:
            fallback["code"] = payload["code"]
    return json.dumps(fallback, ensure_ascii=False, indent=2)


def _normalize(result: dict) -> dict:
    if "ok" in result and "summary" in result:
        return result
    if result.get("ok") is False:
        summary = str(result.get("error") or "Tool execution failed.")
        return {"ok": False, "summary": summary, **result}
    return {
        "ok": bool(result.get("ok", True)),
        "summary": str(result.get("summary") or "Tool completed."),
        "data": result,
    }


def _truncate(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    omitted = len(value) - max_chars
    return f"{value[:max_chars]}... [truncated {omitted} chars]"
