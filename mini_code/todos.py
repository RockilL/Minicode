from __future__ import annotations

from .tool_results import error, ok


VALID_STATUSES = {"pending", "in_progress", "completed", "cancelled"}


class TodoStore:
    def __init__(self) -> None:
        self._items: list[dict[str, str]] = []

    def write(self, args: dict) -> dict:
        raw_todos = args.get("todos")
        merge = bool(args.get("merge", False))
        if not isinstance(raw_todos, list):
            return error("todos must be a list.", "INVALID_TODOS")

        todos: list[dict[str, str]] = []
        for item in raw_todos:
            if not isinstance(item, dict):
                return error("Each todo must be an object.", "INVALID_TODO_ITEM")
            todo_id = str(item.get("id") or "").strip()
            content = str(item.get("content") or "").strip()
            status = str(item.get("status") or "").strip()
            if not todo_id or not content or status not in VALID_STATUSES:
                return error(
                    "Each todo needs id, content, and a valid status.",
                    "INVALID_TODO_ITEM",
                    {"validStatuses": sorted(VALID_STATUSES)},
                )
            todos.append({"id": todo_id, "content": content, "status": status})

        if merge:
            by_id = {item["id"]: dict(item) for item in self._items}
            for item in todos:
                by_id[item["id"]] = item
            self._items = list(by_id.values())
        else:
            self._items = todos

        in_progress = [item for item in self._items if item["status"] == "in_progress"]
        if len(in_progress) > 1:
            return error(
                "Only one todo should be in_progress at a time.",
                "MULTIPLE_IN_PROGRESS",
                {"ids": [item["id"] for item in in_progress]},
            )

        return ok(self.summary(), {"todos": self._items})

    def prompt_block(self) -> str:
        if not self._items:
            return ""
        lines = ["<todo_state>", "Current session todo list:"]
        for index, item in enumerate(self._items, start=1):
            lines.append(f'{index}. [{item["status"]}] {item["content"]} (id: {item["id"]})')
        lines.append("</todo_state>")
        return "\n".join(lines)

    def summary(self) -> str:
        counts = {status: 0 for status in VALID_STATUSES}
        for item in self._items:
            counts[item["status"]] += 1
        parts = [
            f"{counts[status]} {status}"
            for status in ("pending", "in_progress", "completed", "cancelled")
            if counts[status]
        ]
        suffix = ", ".join(parts) if parts else "empty"
        return f"Todo list updated. {len(self._items)} items: {suffix}."

