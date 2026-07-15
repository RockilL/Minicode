from __future__ import annotations

import json
from typing import Any


def build_approval_card(tool_name: str, args: dict) -> dict[str, Any]:
    risk = assess_risk(tool_name, args)
    return {
        "type": "approval_card",
        "version": "1.0",
        "title": f"Approve tool: {tool_name}",
        "tool": tool_name,
        "risk": risk,
        "argument_preview": _preview_args(args),
        "actions": [
            {"id": "approve_once", "label": "Approve once", "style": "primary"},
            {"id": "deny", "label": "Deny", "style": "danger"},
        ],
    }


def assess_risk(tool_name: str, args: dict) -> dict[str, Any]:
    reasons: list[str] = []
    level = 1

    if tool_name in {"write_file", "edit_file"}:
        level = max(level, 2)
        reasons.append("This tool changes workspace files.")

    if tool_name == "run_shell":
        command = str(args.get("command") or "")
        lowered = command.lower()
        level = max(level, 3)
        reasons.append("Shell commands can read or mutate local state.")
        if any(fragment in lowered for fragment in ("remove-item", " rm ", "del ", "erase ", "rmdir ")):
            level = max(level, 5)
            reasons.append("Command resembles a delete operation.")
        if any(fragment in lowered for fragment in ("curl ", "wget ", "invoke-webrequest")):
            level = max(level, 4)
            reasons.append("Command may access the network.")
        if any(fragment in lowered for fragment in ("git reset", "git clean")):
            level = max(level, 5)
            reasons.append("Command can discard repository state.")

    if not reasons:
        reasons.append("This action is expected to be low risk.")

    label = "low" if level <= 1 else "medium" if level <= 2 else "high" if level <= 4 else "critical"
    return {"level": level, "label": label, "reasons": reasons}


def render_approval_card(card: dict[str, Any]) -> str:
    risk = card["risk"]
    lines = [
        "",
        "[approval card]",
        f"title: {card['title']}",
        f"risk: {risk['label']} ({risk['level']}/5)",
        "reasons:",
    ]
    lines.extend(f"- {reason}" for reason in risk["reasons"])
    lines.append("arguments:")
    lines.append(json.dumps(card["argument_preview"], ensure_ascii=False, indent=2))
    return "\n".join(lines)


def _preview_args(args: dict) -> dict[str, Any]:
    preview: dict[str, Any] = {}
    for key, value in args.items():
        if isinstance(value, str) and len(value) > 500:
            preview[key] = f"{value[:500]}... [truncated {len(value) - 500} chars]"
        else:
            preview[key] = value
    return preview

