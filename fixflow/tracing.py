from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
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

def build_trace_tree(
    *,
    run_id: str,
    run_name: str,
    inputs: dict[str, Any],
    outputs: dict[str, Any],
    events: list[dict[str, Any]],
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    child_runs: list[dict[str, Any]] = []
    for index, event in enumerate(events, start=1):
        key = (event.get("node"), event.get("visit_id"))
        if child_runs and child_runs[-1]["_key"] == key:
            run = child_runs[-1]
        else:
            run = {
                "_key": key,
                "name": event.get("node"),
                "run_type": "chain",
                "tags": [f"node:{event.get('node')}"] + ([f"visit:{event['visit_id']}"] if event.get("visit_id") else []),
                "events": [],
            }
            child_runs.append(run)
        run["events"].append({"sequence": index, **event})
    for run in child_runs:
        run.pop("_key", None)
        run["outputs"] = run["events"][-1].get("outputs") if run["events"] else None
    return {
        "id": run_id,
        "name": run_name,
        "run_type": "chain",
        "start_time": events[0]["started_at"] if events else _now_iso(),
        "end_time": _now_iso(),
        "tags": tags or [],
        "extra": {"metadata": metadata or {}},
        "inputs": _truncate(inputs),
        "outputs": _truncate(outputs),
        "child_runs": child_runs,
        "events": events,
    }

def save_trace(trace: dict[str, Any], traces_dir: Path) -> Path:
    traces_dir.mkdir(parents=True, exist_ok=True)
    path = traces_dir / f"{trace['name']}.json"
    path.write_text(json.dumps(trace, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path
