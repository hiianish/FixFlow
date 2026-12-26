from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from .agents.decision import DecisionAgent
from .config import Settings
from .context import AppContext
from .db.mongo import MongoStore
from .db.postgres import PostgresStore
from .db.seed_data import seed_postgres
from .domain import tomorrow, utcnow_iso
from .graph import FixFlowWorkflow
from .rag import RAGService
from .tracing import build_trace_tree, save_trace

def build_context(settings: Settings | None = None, *, configure_tracing: bool = True) -> AppContext:
    settings = settings or Settings.from_env()
    if configure_tracing:
        settings.configure_tracing()
    store = PostgresStore(settings.postgres_dsn)
    mongo = MongoStore(settings.mongo_uri, settings.mongo_db)
    rag = RAGService(settings.faq_path, settings)
    return AppContext(settings=settings, store=store, mongo=mongo, rag=rag)

def load_scenarios(settings: Settings) -> list[dict[str, Any]]:
    data = json.loads(settings.scenarios_path.read_text(encoding="utf-8"))
    return data["scenarios"]

def scripts_by_visit(settings: Settings) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for s in load_scenarios(settings):
        result[s["visit_id"]] = {
            "case": s["case"],
            "scenario_id": s["scenario_id"],
            "title": s["title"],
            "call_inputs": s["call_inputs"],
            "detail_inputs": s["detail_inputs"],
        }
    return result

def reset_database(ctx: AppContext) -> None:
    ctx.store.init_schema()
    seed_postgres(ctx.store, tomorrow())
    ctx.mongo.reset()
    ctx.mongo.ensure_indexes()

@dataclass
class RunResult:
    run_id: str
    run_name: str
    trace_path: Any
    state: dict[str, Any]

    @property
    def outcomes(self) -> list[dict[str, Any]]:
        return list(self.state.get("outcomes") or [])

    @property
    def decision(self) -> dict[str, Any]:
        return dict(self.state.get("decision_summary") or {})

    def decision_for(self, visit_id: str) -> dict[str, Any] | None:
        for d in self.decision.get("decisions", []):
            if d["visit_id"] == visit_id:
                return d
        return None

def run_workflow(
    ctx: AppContext,
    visit_ids: list[str],
    scripts: dict[str, dict[str, Any]],
    *,
    run_name: str,
    interactive: bool = False,
    allocate_waitlist: bool = True,
    tags: list[str] | None = None,
) -> RunResult:
    started_at = utcnow_iso()
    run_id = f"{run_name}-{uuid.uuid4().hex[:8]}"
    tags = list(tags or [])
    workflow = FixFlowWorkflow(ctx)
    initial_state: dict[str, Any] = {
        "run_id": run_id,
        "run_name": run_name,
        "queue": list(visit_ids),
        "scripts": scripts,
        "interactive": bool(interactive),
        "allocate_waitlist": bool(allocate_waitlist),
        "outcomes": [],
        "trace_events": [],
        "decision_summary": None,
    }
    config = {
        "configurable": {"thread_id": run_id},
        "run_name": run_name,
        "tags": ["fixflow-voice-agent"] + tags,
        "metadata": {"run_id": run_id, "visit_ids": ",".join(visit_ids)},
    }
    final_state = workflow.app.invoke(initial_state, config=config)
    decision = final_state.get("decision_summary") or {}
    reasons = {d["visit_id"]: d for d in decision.get("decisions", []) if d.get("visit_id")}

    trace = build_trace_tree(
        run_id=run_id,
        run_name=run_name,
        inputs={
            "visit_ids": list(visit_ids),
            "interactive": bool(interactive),
            "allocate_waitlist": bool(allocate_waitlist),
            "scripts": {
                k: {"call_inputs": v.get("call_inputs", []), "detail_inputs": v.get("detail_inputs", [])}
                for k, v in scripts.items()
            },
        },
        outputs={
            "counts": decision.get("counts"),
            "outcomes": [
                {
                    "visit_id": o["visit_id"],
                    "status": o["status"],
                    "call_outcome": o["call_outcome"],
                    "human_handoff": bool(o.get("handoff")),
                    "reason": (reasons.get(o["visit_id"]) or {}).get("reason"),
                }
                for o in final_state.get("outcomes", [])
            ],
        },
        events=final_state.get("trace_events", []),
        tags=["fixflow-voice-agent"] + tags,
        metadata={
            "run_id": run_id,
            "run_name": run_name,
            "provider": ctx.settings.llm_provider,
            "langsmith_cloud_tracing": bool(ctx.settings.langsmith_tracing and ctx.settings.langsmith_api_key),
            "started_at": started_at,
        },
    )
    trace_path = save_trace(trace, ctx.settings.traces_dir)

    ctx.mongo.save_agent_run(
        {
            "run_id": run_id,
            "run_name": run_name,
            "started_at": started_at,
            "finished_at": utcnow_iso(),
            "visit_ids": list(visit_ids),
            "interactive": bool(interactive),
            "allocate_waitlist": bool(allocate_waitlist),
            "tags": tags,
            "local_trace_path": str(trace_path),
            "provider": ctx.settings.llm_provider,
            "outcomes": [
                {
                    "visit_id": o["visit_id"],
                    "status": o["status"],
                    "call_outcome": o["call_outcome"],
                    "priority": o["priority"],
                    "human_handoff": bool(o.get("handoff")),
                }
                for o in final_state.get("outcomes", [])
            ],
            "decision_counts": decision.get("counts"),
            "trace_event_count": len(final_state.get("trace_events", [])),
        }
    )
    return RunResult(run_id=run_id, run_name=run_name, trace_path=trace_path, state=final_state)

def run_batch(
    ctx: AppContext,
    *,
    run_name: str = "batch-run",
    interactive: bool = False,
    allocate_waitlist: bool = True,
    visit_ids: list[str] | None = None,
    tags: list[str] | None = None,
) -> RunResult:
    if visit_ids is None:
        visit_ids = ctx.store.list_booking_visit_ids(tomorrow())
    all_scripts = scripts_by_visit(ctx.settings)
    scripts = {}
    for vid in visit_ids:
        sc = all_scripts.get(vid) or {"call_inputs": [{"type": "dtmf", "value": "1"}], "detail_inputs": []}
        scripts[vid] = {"call_inputs": sc["call_inputs"], "detail_inputs": sc["detail_inputs"]}
    return run_workflow(
        ctx, visit_ids, scripts, run_name=run_name, interactive=interactive,
        allocate_waitlist=allocate_waitlist, tags=tags or ["batch"],
    )

def run_case(
    ctx: AppContext,
    case: int,
    *,
    run_name: str | None = None,
    interactively: bool = False,
    tags: list[str] | None = None,
) -> RunResult:
    scenarios = load_scenarios(ctx.settings)
    scenario = next((s for s in scenarios if int(s["case"]) == int(case)), None)
    if scenario is None:
        raise ValueError(f"No scenario for case {case}")
    scripts = {
        scenario["visit_id"]: {
            "call_inputs": scenario["call_inputs"],
            "detail_inputs": scenario["detail_inputs"],
        }
    }
    return run_workflow(
        ctx,
        [scenario["visit_id"]],
        scripts,
        run_name=run_name or scenario["scenario_id"],
        interactive=interactively,
        allocate_waitlist=False,
        tags=tags or [f"case:{case}"],
    )
