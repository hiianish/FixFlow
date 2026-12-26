from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_event(
    *,
    node: str,
    step: str,
    visit_id: str | None = None,
    inputs: dict[str, Any] | None = None,
    outputs: dict[str, Any] | None = None,
    prompt: str | None = None,
    provider: str | None = None,
    started: float | None = None,
    duration_ms: float | None = None,
    status: str = "ok",
    tags: list[str] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    if duration_ms is None:
        duration_ms = (time.perf_counter() - started) * 1000 if started is not None else 0.0
    return {
        "node": node,
        "step": step,
        "visit_id": visit_id,
        "started_at": _now_iso(),
        "duration_ms": round(duration_ms, 2),
        "inputs": _truncate(inputs),
        "outputs": _truncate(outputs),
        "prompt": _truncate_text(prompt, 6000) if prompt else None,
        "provider": provider,
        "status": status,
        "tags": tags or [],
        "error": error,
    }


def _truncate(value: Any, depth: int = 0) -> Any:
    if depth > 6:
        return "..."
    if isinstance(value, str):
        return _truncate_text(value, 3000)
    if isinstance(value, dict):
        return {k: _truncate(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_truncate(v, depth + 1) for v in value[:60]]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)


def _truncate_text(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n... [truncated {len(text) - limit} chars]"
