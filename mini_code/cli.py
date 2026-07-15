from __future__ import annotations

import argparse
import os
from pathlib import Path

from .agent import create_agent
from .llm import AnthropicClient, MockLLM


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mini-code",
        description="A small educational coding-agent harness.",
    )
    parser.add_argument("task", nargs="+", help="Task for the coding agent.")
    parser.add_argument(
        "--workspace",
        default=".",
        help="Workspace root. File tools cannot escape this directory.",
    )
    parser.add_argument(
        "--provider",
        choices=["auto", "anthropic", "mock"],
        default="auto",
        help="LLM provider. auto uses Anthropic when key and model are set, otherwise mock.",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("ANTHROPIC_MODEL"),
        help="Anthropic model id. Can also be set with ANTHROPIC_MODEL.",
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=12,
        help="Maximum model/tool loop iterations.",
    )
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Run mutating tools without prompting.",
    )
    parser.add_argument(
        "--skill-dir",
        action="append",
        default=[],
        help="Additional directory containing skill subfolders with SKILL.md.",
    )
    parser.add_argument(
        "--trace-file",
        help="Write JSONL trace events for the agent run.",
    )
    return parser


def make_llm(provider: str, model: str | None):
    api_key = os.environ.get("ANTHROPIC_API_KEY")

    if provider == "auto":
        provider = "anthropic" if api_key and model else "mock"

    if provider == "mock":
        return MockLLM()

    if not api_key:
        raise SystemExit("ANTHROPIC_API_KEY is required for --provider anthropic.")
    if not model:
        raise SystemExit(
            "ANTHROPIC_MODEL or --model is required for --provider anthropic."
        )
    return AnthropicClient(api_key=api_key, model=model)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    task = " ".join(args.task)
    workspace = Path(args.workspace).expanduser()

    llm = make_llm(args.provider, args.model)
    agent = create_agent(
        workspace_path=workspace,
        llm=llm,
        auto_approve=args.auto_approve,
        max_turns=args.max_turns,
        skill_dirs=args.skill_dir,
        trace_file=args.trace_file,
    )
    return agent.run(task)


if __name__ == "__main__":
    raise SystemExit(main())
