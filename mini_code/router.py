from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RouteDecision:
    route: str
    reason: str
    suggested_tools: tuple[str, ...]

    def prompt_block(self) -> str:
        tools = ", ".join(self.suggested_tools)
        return (
            "<route_decision>\n"
            f"route: {self.route}\n"
            f"reason: {self.reason}\n"
            f"suggested_tools: {tools}\n"
            "</route_decision>"
        )


def route_task(task: str) -> RouteDecision:
    text = task.lower()
    if any(word in text for word in ("代码", "bug", "测试", "实现", "修改", "refactor", "test", "fix", "implement")):
        return RouteDecision(
            route="coding",
            reason="The task appears to require codebase inspection or code changes.",
            suggested_tools=("todo_write", "glob_search", "search", "read_file"),
        )
    if any(word in text for word in ("总结", "学习", "资料", "文档", "知识库", "rag", "检索", "query", "search docs")):
        return RouteDecision(
            route="knowledge",
            reason="The task appears to require reading and synthesizing local documents.",
            suggested_tools=("kb_search", "read_file", "todo_write"),
        )
    if any(word in text for word in ("分析", "数据", "csv", "表格", "统计", "计算", "python")):
        return RouteDecision(
            route="analysis",
            reason="The task appears to involve data or computational analysis.",
            suggested_tools=("file_info", "read_file", "run_shell"),
        )
    return RouteDecision(
        route="general",
        reason="No specialized route matched strongly.",
        suggested_tools=("list_files", "search", "read_file"),
    )

