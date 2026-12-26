from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["LLM_PROVIDER"] = "mock"
os.environ["OPENAI_API_KEY"] = ""

from fixflow.runner import build_context, reset_database, run_batch, run_case

def _summary(result) -> dict:
    outcome = result.outcomes[0]
    decision = result.decision_for(outcome["visit_id"]) or {}
    trace = json.loads(Path(result.trace_path).read_text(encoding="utf-8"))
    return {
        "run_id": result.run_id,
        "run_name": result.run_name,
        "trace_file": str(Path(result.trace_path).relative_to(ROOT)).replace("\\", "/"),
        "events": len(trace["events"]),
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

    manifest: dict = {
        "note": "Canonical traces generated in deterministic mock LLM mode on a freshly seeded database.",
        "langsmith": {
            "enabled": bool(ctx.settings.langsmith_tracing and ctx.settings.langsmith_api_key),
            "project": ctx.settings.langsmith_project,
            "endpoint": ctx.settings.langsmith_endpoint or "https://api.smith.langchain.com",
        },
    }

    reset_database(ctx)
    success = run_case(ctx, 10, run_name="successful-call-C10-confirmed",
                       tags=["outcome:success", "case:10", "language:en"])
    manifest["successful_trace"] = _summary(success)

    reset_database(ctx)
    failed = run_case(ctx, 1, run_name="failed-call-C01-wrong-key",
                      tags=["outcome:failed", "case:1", "handoff:unconfirmed_callback"])
    manifest["failed_trace"] = _summary(failed)

    reset_database(ctx)
    batch = run_batch(ctx, run_name="batch-run", tags=["batch"])
    trace = json.loads(Path(batch.trace_path).read_text(encoding="utf-8"))
    manifest["batch_run"] = {
        "run_id": batch.run_id,
        "run_name": batch.run_name,
        "trace_file": str(Path(batch.trace_path).relative_to(ROOT)).replace("\\", "/"),
        "events": len(trace["events"]),
        "counts": batch.decision.get("counts"),
        "outcomes": [
            {"visit_id": o["visit_id"], "customer": o["customer_name"], "status": o["status"],
             "call_outcome": o["call_outcome"], "human_handoff": bool(o.get("handoff"))}
            for o in sorted(batch.outcomes, key=lambda o: o["visit_id"])
        ],
    }

    manifest_path = ctx.settings.traces_dir / "trace_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print("Trace manifest:", manifest_path)
    for key in ("successful_trace", "failed_trace"):
        item = manifest[key]
        print(f"\n{key}: {item['run_name']}  ({item['events']} events)")
        print(f"  file: {item['trace_file']}")
        print(f"  outcome: {item['outcome']}")
    print(f"\nbatch_run: {manifest['batch_run']['run_name']}  ({manifest['batch_run']['events']} events) -> databases left in the documented demo state")
    if manifest["langsmith"]["enabled"]:
        print(f"\nLangSmith tracing is ON -> open project '{ctx.settings.langsmith_project}' and look for the run names above.")
    else:
        print("\nLangSmith cloud tracing is OFF (no LANGSMITH_API_KEY). Local traces were written; "
              "set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env to upload the same runs.")

if __name__ == "__main__":
    main()
