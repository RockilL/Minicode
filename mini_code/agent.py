from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .approval import build_approval_card, render_approval_card
from .llm import AssistantTurn, LLMClient
from .prompts import build_system_prompt
from .router import RouteDecision, route_task
from .tool_results import error, format_tool_result_for_model
from .tools import ToolRegistry
from .trace import TraceRecorder
from .workspace import Workspace


ApprovalCallback = Callable[[dict], bool]


@dataclass(frozen=True)
class AgentConfig:
    max_turns: int = 12
    auto_approve: bool = False
    trace_file: Path | None = None


class MiniCodeAgent:
    def __init__(
        self,
        workspace: Workspace,
        llm: LLMClient,
        tools: ToolRegistry,
        config: AgentConfig | None = None,
        approve: ApprovalCallback | None = None,
    ) -> None:
        self.workspace = workspace
        self.llm = llm
        self.tools = tools
        self.config = config or AgentConfig()
        self.approve = approve or (lambda _card: False)
        self.trace = TraceRecorder()
        self.route: RouteDecision | None = None

    def run(self, task: str) -> int:
        messages: list[dict] = [{"role": "user", "content": task}]
        self.route = route_task(task)
        self.trace.emit("decision", "router", route=self.route.route, reason=self.route.reason)

        try:
            for turn_index in range(1, self.config.max_turns + 1):
                system_prompt = build_system_prompt(
                    self.workspace,
                    runtime_context=self._runtime_context(),
                )
                with self.trace.span("model.call", turn=turn_index, route=self.route.route):
                    turn = self.llm.complete(
                        system_prompt=system_prompt,
                        messages=messages,
                        tools=self.tools.schemas(),
                    )
                self._print_text(turn)
                messages.append({"role": "assistant", "content": turn.raw_content})

                if not turn.tool_calls:
                    self.trace.emit("finish", "agent.run", turn=turn_index)
                    return 0

                tool_results = []
                for call in turn.tool_calls:
                    result = self._execute_tool(call.name, call.input)
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": call.id,
                            "content": format_tool_result_for_model(call.name, result),
                            "is_error": not result.get("ok", False),
                        }
                    )

                messages.append({"role": "user", "content": tool_results})

            print(f"\nStopped after {self.config.max_turns} turns.")
            self.trace.emit("stop", "agent.run", reason="max_turns")
            return 1
        finally:
            if self.config.trace_file:
                self.trace.save_jsonl(self.config.trace_file)

    def _execute_tool(self, name: str, args: dict) -> dict:
        try:
            tool = self.tools.get(name)
        except KeyError as exc:
            return error(str(exc), "UNKNOWN_TOOL", {"tool": name})

        if tool.needs_approval and not self.config.auto_approve:
            card = build_approval_card(name, args)
            self.trace.emit("approval", "approval.card", tool=name, risk=card["risk"])
            print(render_approval_card(card))
            if not self.approve(card):
                return {
                    "ok": False,
                    "summary": "User rejected tool execution.",
                    "error": "User rejected tool execution.",
                    "code": "USER_REJECTED_TOOL",
                    "details": {"tool": name, "approval_card": card},
                }

        print(f"\n[tool] {name}")
        with self.trace.span(f"tool.{name}", tool=name):
            result = self.tools.execute(name, args)
        if result.get("ok"):
            print(f"[tool] ok: {result.get('summary', 'completed')}")
        else:
            print(f"[tool] error: {result.get('summary', 'unknown error')}")
        return result

    def _runtime_context(self) -> str:
        blocks = []
        if self.route:
            blocks.append(self.route.prompt_block())
        tool_context = self.tools.prompt_context()
        if tool_context:
            blocks.append(tool_context)
        trace_context = self.trace.prompt_block()
        if trace_context:
            blocks.append(trace_context)
        return "\n\n".join(blocks)

    @staticmethod
    def _print_text(turn: AssistantTurn) -> None:
        for text in turn.text:
            clean = text.rstrip()
            if clean:
                print(f"\n{clean}")


def default_approval_prompt(card: dict) -> bool:
    answer = input(f"Choose action for {card['tool']} [approve_once/deny]: ").strip().lower()
    return answer in {"approve_once", "approve", "a", "y", "yes"}


def create_agent(
    *,
    workspace_path: str | Path,
    llm: LLMClient,
    auto_approve: bool = False,
    max_turns: int = 12,
    skill_dirs: list[str | Path] | None = None,
    trace_file: str | Path | None = None,
) -> MiniCodeAgent:
    workspace = Workspace(workspace_path)
    tools = ToolRegistry.default(workspace, skill_dirs=skill_dirs)
    return MiniCodeAgent(
        workspace=workspace,
        llm=llm,
        tools=tools,
        config=AgentConfig(
            max_turns=max_turns,
            auto_approve=auto_approve,
            trace_file=Path(trace_file) if trace_file else None,
        ),
        approve=default_approval_prompt,
    )
