from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

os.environ["LLM_PROVIDER"] = "mock"
os.environ["OPENAI_API_KEY"] = ""

from fixflow.runner import build_context, reset_database, run_batch, run_case


def _summary(result) -> dict:
    outcome = result.outcomes[0]
    decision = result.decision_for(outcome["visit_id"]) or {}
    return {
        "run_id": result.run_id,
        "run_name": result.run_name,
        "events": len(result.state.get("trace_events", [])),
        "outcome": {
            "visit_id": outcome["visit_id"],
            "customer": outcome["customer_name"],
            "status": outcome["status"],
            "call_outcome": outcome["call_outcome"],
            "human_handoff": bool(outcome.get("handoff")),
            "human_kind": (outcome.get("handoff") or {}).get("kind"),
            "decision_action": decision.get("action"),
            "reason": decision.get("reason"),
        },
    }


def main() -> None:
    ctx = build_context()
    if not (ctx.store.ping() and ctx.mongo.ping()):
        raise SystemExit("PostgreSQL/MongoDB not reachable - run `docker compose up -d` first.")
    tracing_on = bool(ctx.settings.langsmith_tracing and ctx.settings.langsmith_api_key)
    project = ctx.settings.langsmith_project

    reset_database(ctx)
    success = run_case(ctx, 10, run_name="successful-call-C10-confirmed",
                       tags=["outcome:success", "case:10", "language:en"])

    reset_database(ctx)
    failed = run_case(ctx, 1, run_name="failed-call-C01-wrong-key",
                      tags=["outcome:failed", "case:1", "handoff:unconfirmed_callback"])

    reset_database(ctx)
    batch = run_batch(ctx, run_name="batch-run", tags=["batch"])
    batch_events = len(batch.state.get("trace_events", []))

    for label, summary in (("successful_trace", _summary(success)), ("failed_trace", _summary(failed))):
        print(f"{label}: {summary['run_name']}  ({summary['events']} events)")
        print(f"  outcome: {summary['outcome']}")
    print(f"batch_run: {batch.run_name}  ({batch_events} events) -> databases left in the documented demo state")
    print(f"  counts: {batch.decision.get('counts')}")

    if tracing_on:
        print(f"\nLangSmith tracing is ON -> runs were sent to project '{project}'.")
        print("Open https://smith.langchain.com, choose the project and open the latest run for each name above (filter by tag to tell repeats apart).")
    else:
        print("\nLangSmith tracing is OFF (LANGSMITH_TRACING / LANGSMITH_API_KEY not set in .env).")
        print("The runs above executed locally but nothing was uploaded; enable tracing in .env and run this script again.")


if __name__ == "__main__":
    main()
