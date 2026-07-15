from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class TraceEvent:
    event: str
    node: str
    at: float
    duration_ms: float | None = None
    data: dict[str, Any] = field(default_factory=dict)


class TraceRecorder:
    def __init__(self) -> None:
        self.session_id = uuid.uuid4().hex[:12]
        self.events: list[TraceEvent] = []

    def emit(self, event: str, node: str, **data: Any) -> None:
        self.events.append(TraceEvent(event=event, node=node, at=time.time(), data=data))

    def span(self, node: str, **data: Any) -> "TraceSpan":
        return TraceSpan(self, node, data)

    def prompt_block(self) -> str:
        if not self.events:
            return ""
        latest = self.events[-8:]
        lines = ["<trace_summary>", f"session_id: {self.session_id}"]
        for item in latest:
            duration = "" if item.duration_ms is None else f" duration_ms={item.duration_ms:.1f}"
            lines.append(f"- {item.event}:{item.node}{duration}")
        lines.append("</trace_summary>")
        return "\n".join(lines)

    def save_jsonl(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="\n") as handle:
            for event in self.events:
                handle.write(
                    json.dumps(
                        {
                            "session_id": self.session_id,
                            "event": event.event,
                            "node": event.node,
                            "at": event.at,
                            "duration_ms": event.duration_ms,
                            "data": event.data,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )


class TraceSpan:
    def __init__(self, recorder: TraceRecorder, node: str, data: dict[str, Any]) -> None:
        self.recorder = recorder
        self.node = node
        self.data = data
        self.started_at = 0.0

    def __enter__(self) -> "TraceSpan":
        self.started_at = time.perf_counter()
        self.recorder.emit("start", self.node, **self.data)
        return self

    def __exit__(self, exc_type, exc, _tb) -> None:
        duration_ms = (time.perf_counter() - self.started_at) * 1000
        data = dict(self.data)
        if exc is not None:
            data["error"] = str(exc)
        self.recorder.events.append(
            TraceEvent(
                event="end" if exc is None else "error",
                node=self.node,
                at=time.time(),
                duration_ms=duration_ms,
                data=data,
            )
        )

