from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass(frozen=True)
class AssistantTurn:
    text: list[str]
    tool_calls: list[ToolCall]
    raw_content: list[dict]


class LLMClient(Protocol):
    def complete(
        self,
        *,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
    ) -> AssistantTurn:
        raise NotImplementedError


class AnthropicClient:
    endpoint = "https://api.anthropic.com/v1/messages"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        max_tokens: int = 4096,
        timeout_seconds: int = 120,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.timeout_seconds = timeout_seconds

    def complete(
        self,
        *,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
    ) -> AssistantTurn:
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system_prompt,
            "messages": messages,
            "tools": tools,
        }
        data = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=data,
            method="POST",
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout_seconds
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Anthropic API error {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach Anthropic API: {exc}") from exc

        return parse_anthropic_content(payload.get("content", []))


class MockLLM:
    """A deterministic provider for learning the harness without API keys."""

    def complete(
        self,
        *,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
    ) -> AssistantTurn:
        del system_prompt, tools
        saw_tool_result = any(
            isinstance(message.get("content"), list)
            and any(block.get("type") == "tool_result" for block in message["content"])
            for message in messages
        )

        if not saw_tool_result:
            content = [
                {
                    "type": "text",
                    "text": "我先用 list_files 看一眼工作区。这是 mock provider，演示的是 harness 流程。",
                },
                {
                    "type": "tool_use",
                    "id": "mock_tool_1",
                    "name": "list_files",
                    "input": {"path": ".", "recursive": False, "max_entries": 25},
                },
            ]
            return parse_anthropic_content(content)

        content = [
            {
                "type": "text",
                "text": "演示完成：模型发起工具调用，harness 执行本地工具，并把结果作为 tool_result 回填给模型。换成 Anthropic provider 后，这个循环就是一个最小可用的 coding agent。",
            }
        ]
        return parse_anthropic_content(content)


def parse_anthropic_content(content: list[dict]) -> AssistantTurn:
    text: list[str] = []
    tool_calls: list[ToolCall] = []
    for block in content:
        block_type = block.get("type")
        if block_type == "text":
            text.append(str(block.get("text", "")))
        elif block_type == "tool_use":
            tool_calls.append(
                ToolCall(
                    id=str(block.get("id", "")),
                    name=str(block.get("name", "")),
                    input=block.get("input") or {},
                )
            )
    return AssistantTurn(text=text, tool_calls=tool_calls, raw_content=content)

