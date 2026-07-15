from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from typing import Any

from .router import route_task
from .tool_results import error, ok
from .workspace import Workspace


@dataclass(frozen=True)
class AgentCapability:
    name: str
    description: str
    suggested_tools: tuple[str, ...]
    input_contract: dict[str, Any]
    output_contract: dict[str, Any]


CAPABILITIES: tuple[AgentCapability, ...] = (
    AgentCapability(
        name="coding",
        description="Inspect code, make focused edits, and verify changes.",
        suggested_tools=("todo_write", "glob_search", "search", "read_file", "edit_file", "run_shell"),
        input_contract={"task": "string", "workspace": "path", "constraints": "string[]"},
        output_contract={"summary": "string", "changed_files": "path[]", "verification": "string[]"},
    ),
    AgentCapability(
        name="knowledge",
        description="Study local docs with Small-to-Big retrieval and synthesize evidence-backed answers.",
        suggested_tools=("kb_search", "read_file", "todo_write"),
        input_contract={"question": "string", "path": "path?", "top_k": "integer?"},
        output_contract={"answer": "string", "evidence": "path#line[]"},
    ),
    AgentCapability(
        name="analysis",
        description="Analyze files or data with bounded local commands.",
        suggested_tools=("file_info", "read_file", "run_shell"),
        input_contract={"question": "string", "files": "path[]"},
        output_contract={"findings": "string[]", "artifacts": "path[]"},
    ),
    AgentCapability(
        name="reviewer",
        description="Review proposed work for missing evidence, risky tools, and verification gaps.",
        suggested_tools=("read_file", "search", "trace_summary"),
        input_contract={"trace": "jsonl?", "changed_files": "path[]?"},
        output_contract={"findings": "finding[]", "residual_risk": "string"},
    ),
    AgentCapability(
        name="orchestrator",
        description="Split complex work into specialist subtask envelopes and dependency layers.",
        suggested_tools=("recursive_delegate", "a2a_delegate", "todo_write"),
        input_contract={"task": "string", "artifacts": "path[]?", "max_subtasks": "integer?"},
        output_contract={"parent": "envelope", "subtasks": "envelope[]", "execution_layers": "string[][]"},
    ),
)


def agent_card(workspace: Workspace, args: dict) -> dict:
    del args
    card = {
        "name": "MiniCode",
        "version": "0.3.0",
        "protocol": "mini-a2a",
        "workspace": str(workspace.root),
        "description": "A local coding-agent harness with skills, tools, routing, trace, and Small-to-Big retrieval.",
        "capabilities": [
            {
                "name": item.name,
                "description": item.description,
                "suggested_tools": list(item.suggested_tools),
                "input_contract": item.input_contract,
                "output_contract": item.output_contract,
            }
            for item in CAPABILITIES
        ],
        "action_handlers": [
            "read_file",
            "search",
            "kb_search",
            "edit_file",
            "run_shell",
            "todo_write",
            "a2a_delegate",
            "recursive_delegate",
        ],
        "safety": {
            "workspace_boundary": True,
            "mutating_tools_require_approval": True,
            "approval_card_protocol": "approval_card/1.0",
            "trace_jsonl_supported": True,
        },
    }
    return ok("Returned MiniCode A2A-style agent card.", card)


def a2a_delegate(workspace: Workspace, args: dict) -> dict:
    task = str(args.get("task") or "").strip()
    if not task:
        return error("task is required.", "INVALID_A2A_TASK")

    explicit_target = str(args.get("target_agent") or "").strip().lower()
    route = explicit_target or route_task(task).route
    capability = _find_capability(route)
    if capability is None:
        return error(f"Unknown target agent: {route}", "UNKNOWN_A2A_TARGET")

    artifacts = args.get("artifacts") or []
    if not isinstance(artifacts, list):
        return error("artifacts must be a list of paths.", "INVALID_A2A_ARTIFACTS")

    envelope = _build_envelope(
        workspace=workspace,
        task=task,
        capability=capability,
        artifacts=[str(item) for item in artifacts],
    )
    return ok(f"Created A2A delegation envelope for {capability.name}.", envelope)


def recursive_delegate(workspace: Workspace, args: dict) -> dict:
    task = str(args.get("task") or "").strip()
    if not task:
        return error("task is required.", "INVALID_RECURSIVE_TASK")

    artifacts = args.get("artifacts") or []
    if not isinstance(artifacts, list):
        return error("artifacts must be a list of paths.", "INVALID_RECURSIVE_ARTIFACTS")
    artifact_paths = [str(item) for item in artifacts]

    max_subtasks = max(2, min(6, int(args.get("max_subtasks") or 4)))
    include_reviewer = bool(args.get("include_reviewer", True))
    selected = _select_recursive_agents(task, max_subtasks=max_subtasks, include_reviewer=include_reviewer)

    parent_capability = _find_capability("orchestrator")
    if parent_capability is None:
        return error("orchestrator capability is missing.", "ORCHESTRATOR_MISSING")

    parent = _build_envelope(
        workspace=workspace,
        task=task,
        capability=parent_capability,
        artifacts=artifact_paths,
        envelope_type="recursive_parent",
    )

    subtasks = []
    for agent_name in selected:
        capability = _find_capability(agent_name)
        if capability is None:
            continue
        subtask_text = _subtask_prompt(task, agent_name)
        envelope = _build_envelope(
            workspace=workspace,
            task=subtask_text,
            capability=capability,
            artifacts=artifact_paths,
            parent_id=parent["id"],
            envelope_type="recursive_child",
        )
        envelope["depends_on"] = _dependencies_for(agent_name, subtasks)
        subtasks.append(envelope)

    execution_layers = _execution_layers(subtasks)
    plan = {
        "pattern": "recursive_agent_harness",
        "parent": parent,
        "subtasks": subtasks,
        "execution_layers": execution_layers,
        "merge_policy": {
            "primary_aggregator": "reviewer" if any(item["target_agent"] == "reviewer" for item in subtasks) else "orchestrator",
            "require_evidence_for_claims": True,
            "reject_on_failed_dependency": True,
        },
    }
    return ok(
        f"Created recursive delegation plan with {len(subtasks)} specialist subtask(s).",
        plan,
    )


def _find_capability(name: str) -> AgentCapability | None:
    normalized = re.sub(r"[^a-z0-9_-]+", "", name.lower())
    for item in CAPABILITIES:
        if item.name == normalized:
            return item
    return None


def _build_envelope(
    *,
    workspace: Workspace,
    task: str,
    capability: AgentCapability,
    artifacts: list[str],
    parent_id: str | None = None,
    envelope_type: str = "single_task",
) -> dict:
    envelope = {
        "id": _stable_id(task, capability.name),
        "type": envelope_type,
        "protocol": "mini-a2a",
        "created_at": int(time.time()),
        "source_agent": "MiniCode",
        "target_agent": capability.name,
        "task": task,
        "workspace": str(workspace.root),
        "artifacts": artifacts,
        "suggested_tools": list(capability.suggested_tools),
        "input_contract": capability.input_contract,
        "expected_output": capability.output_contract,
        "handoff_policy": {
            "preserve_trace": True,
            "return_evidence": capability.name in {"knowledge", "reviewer"},
            "ask_before_mutation": capability.name in {"coding", "analysis"},
        },
    }
    if parent_id:
        envelope["parent_id"] = parent_id
    return envelope


def _select_recursive_agents(task: str, *, max_subtasks: int, include_reviewer: bool) -> list[str]:
    text = task.lower()
    selected: list[str] = []

    if any(marker in text for marker in ("总结", "学习", "文档", "资料", "rag", "检索", "readme", "architecture")):
        selected.append("knowledge")
    if any(marker in text for marker in ("数据", "分析", "csv", "统计", "benchmark", "metric")):
        selected.append("analysis")
    if any(marker in text for marker in ("代码", "实现", "修改", "bug", "测试", "feature", "fix", "refactor", "code")):
        selected.append("coding")

    if not selected:
        selected.append(route_task(task).route)
    selected = [item for item in selected if item in {"coding", "knowledge", "analysis"}]
    if not selected:
        selected = ["knowledge"]

    if include_reviewer:
        selected.append("reviewer")
    return _dedupe(selected)[:max_subtasks]


def _subtask_prompt(task: str, agent_name: str) -> str:
    if agent_name == "knowledge":
        return f"Collect source-backed context for this parent task: {task}"
    if agent_name == "analysis":
        return f"Analyze data, constraints, metrics, and risks for this parent task: {task}"
    if agent_name == "coding":
        return f"Implement the smallest focused code changes needed for this parent task: {task}"
    if agent_name == "reviewer":
        return f"Review child-agent outputs for evidence, safety, verification gaps, and final merge readiness: {task}"
    return task


def _dependencies_for(agent_name: str, existing_subtasks: list[dict]) -> list[str]:
    if agent_name == "reviewer":
        return [item["id"] for item in existing_subtasks]
    if agent_name == "coding":
        return [item["id"] for item in existing_subtasks if item["target_agent"] in {"knowledge", "analysis"}]
    return []


def _execution_layers(subtasks: list[dict]) -> list[list[str]]:
    remaining = {item["id"]: item for item in subtasks}
    completed: set[str] = set()
    layers: list[list[str]] = []

    while remaining:
        ready = [
            item_id
            for item_id, item in remaining.items()
            if all(dep in completed for dep in item.get("depends_on", []))
        ]
        if not ready:
            layers.append(list(remaining))
            break
        layers.append(ready)
        completed.update(ready)
        for item_id in ready:
            remaining.pop(item_id, None)
    return layers


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _stable_id(task: str, route: str) -> str:
    digest = hashlib.sha1(f"{route}:{task}".encode("utf-8")).hexdigest()[:12]
    return f"task_{digest}"
