from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Any

import psycopg

from .config import Settings
from .domain import appliance_label, slot_label, tomorrow
from .runner import RunResult, build_context, reset_database, run_batch, run_case

def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

def _print_transcript(turns: list[dict[str, Any]]) -> None:
    for turn in turns:
        speaker = turn.get("speaker", "?")
        kind = turn.get("kind", "")
        text = turn.get("text", "")
        if speaker == "agent":
            label = "AGENT"
        elif speaker == "customer":
            label = "CUSTOMER"
        else:
            label = "  ...  "
        suffix = f"  ({kind})" if kind and kind not in {"message", "menu"} else ""
        print(f"      {label:8s}: {text}{suffix}")

def _print_schedule(rows: list[dict[str, Any]]) -> None:
    current_tech = None
    for row in rows:
        if row["technician_id"] != current_tech:
            current_tech = row["technician_id"]
            print(f"\n  {row['technician_id']} — {row['technician']}")
            print("    " + "-" * 104)
            print(f"    {'Slot':14s} {'Visit':5s} {'Customer':15s} {'Appliance':16s} {'Schedule status':17s} {'Call outcome'}")
            print("    " + "-" * 104)
        print(
            f"    {slot_label(row['slot']):14s} {row['visit_id']:5s} {row['customer']:15s} "
            f"{appliance_label(row['appliance_type']):16s} {row['schedule_status']:17s} {row['call_outcome'] or '—'}"
            + ("  [URGENT]" if row["priority"] == "urgent" else "")
        )

def print_run(ctx, result: RunResult, *, show_transcripts: bool = True) -> None:
    decision = result.decision
    decisions_by_visit = {d["visit_id"]: d for d in decision.get("decisions", []) if d.get("visit_id")}
    transcripts = {
        d["visit_id"]: d
        for d in ctx.mongo.find("call_transcripts", {"run_id": result.run_id}, limit=100)
    }
    print("=" * 112)
    print(f"RUN {result.run_name}  (run_id={result.run_id})   visit date: {tomorrow().isoformat()}")
    mode = (f"real OpenAI model: {ctx.settings.openai_model}"
            if ctx.settings.use_real_llm else "deterministic mock (no LLM key needed)")
    print(f"LLM provider: {ctx.settings.llm_provider} — {mode}"
          + (" · LangSmith tracing ON" if ctx.settings.langsmith_tracing and ctx.settings.langsmith_api_key else " · LangSmith cloud tracing OFF"))
    print("=" * 112)

    for outcome in sorted(result.outcomes, key=lambda o: o["visit_id"]):
        vid = outcome["visit_id"]
        d = decisions_by_visit.get(vid, {})
        decide = decision.get("decisions") or []
        handoff = outcome.get("handoff") or {}
        print(f"\n[{vid}] {outcome['customer_name']}  →  status={outcome['status']}  outcome={outcome['call_outcome']}"
              + (f"  priority={outcome['priority']}" if outcome["priority"] != "normal" else ""))
        if show_transcripts and vid in transcripts:
            _print_transcript(transcripts[vid].get("turns", []))
        print(f"    DECISION: {d.get('action', '—')} | {d.get('reason', '—')}")
        if handoff:
            print(f"    HUMAN HAND-OFF: kind={handoff.get('kind')} priority={handoff.get('priority')}")

    print("\n" + "=" * 112)
    print(f"FINAL SCHEDULE BY TECHNICIAN — {tomorrow().isoformat()}  (active rows: {len(decision.get('schedule', []))})")
    print("=" * 112)
    _print_schedule(decision.get("schedule", []))

    waitlist = decision.get("waitlist_assignments") or []
    if waitlist:
        print("\nWAITING LIST → SCHEDULE")
        for w in waitlist:
            print(f"  {w['waitlist_id']} {w['customer_name']:15s} → {w['visit_id']} with {w['technician_id']} at {slot_label(w['slot'])}  |  {w['reason']}")

    tasks = ctx.store.human_tasks_for_run(result.run_id)
    print(f"\nHUMAN TASK QUEUE ({len(tasks)})")
    for t in tasks:
        print(f"  #{t['id']:<3d} {t['visit_id']} {t['customer_name'] or '':15s} {t['kind']:20s} [{t['priority']:6s}] {t['reason']}")

    counts = decision.get("counts", {})
    print("\nCOUNTS:", json.dumps(counts, ensure_ascii=False))
    langsmith_on = bool(ctx.settings.langsmith_tracing and ctx.settings.langsmith_api_key)
    if langsmith_on:
        print(f"LangSmith: run '{result.run_name}' sent to project '{ctx.settings.langsmith_project}'")
    else:
        print("LangSmith: OFF (set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env to record traces)")
    print(f"MONGO: call_transcripts={ctx.mongo.count('call_transcripts', {'run_id': result.run_id})}, "
          f"extracted_details={ctx.mongo.count('extracted_details', {'run_id': result.run_id})}, "
          f"decision_logs={ctx.mongo.count('decision_logs', {'run_id': result.run_id})}")
    print(f"POSTGRES run rows: call_responses={len(ctx.store.call_responses_for_run(result.run_id))}, "
          f"human_tasks={len(tasks)}")

def cmd_init_db(args) -> None:
    ctx = build_context()
    reset_database(ctx)
    print(f"PostgreSQL schema recreated and seeded for {tomorrow().isoformat()}: "
          f"{ctx.store.count_rows('customers')} customers, {ctx.store.count_rows('visits')} visits, "
          f"{ctx.store.count_rows('technicians')} technicians, {ctx.store.count_rows('final_schedule')} schedule rows, "
          f"{ctx.store.count_rows('waiting_list')} on the waiting list.")
    print(f"MongoDB '{ctx.settings.mongo_db}' reset. Collections: {ctx.mongo.collection_names()}")

def cmd_run(args) -> None:
    ctx = build_context()
    if not (ctx.store.ping() and ctx.mongo.ping()):
        raise SystemExit("PostgreSQL/MongoDB not reachable. Start them with `docker compose up -d` and check .env.")
    result = run_batch(ctx, run_name=args.run_name, interactive=args.interactive, allocate_waitlist=not args.no_waitlist)
    print_run(ctx, result, show_transcripts=not args.no_transcripts)

def cmd_run_case(args) -> None:
    ctx = build_context()
    result = run_case(ctx, args.case, run_name=args.run_name, interactively=getattr(args, "interactive", False))
    print_run(ctx, result, show_transcripts=not args.no_transcripts)

def cmd_ask(args) -> None:
    ctx = build_context()
    answer, debug = ctx.rag.answer(args.question)
    print(f"Q: {args.question}")
    print(f"Retrieved: {[(d['chunk_id'], d['score']) for d in debug['retrieved']]}")
    print(f"Grounded : {answer.grounded}   used={answer.used_chunk_ids}   provider={debug['provider']}")
    print(f"Answer   : {answer.answer}")
    if answer.handoff_reason:
        print(f"Hand-off : {answer.handoff_reason}")

def cmd_schedule(args) -> None:
    ctx = build_context()
    rows = ctx.store.schedule_by_technician(tomorrow())
    print(f"Tomorrow's schedule by technician ({tomorrow().isoformat()}, {len(rows)} active visits):")
    _print_schedule(rows)

def cmd_human_cases(args) -> None:
    ctx = build_context()
    cases = ctx.mongo.human_handoff_cases(args.run_id)
    print(f"Cases sent to a human ({len(cases)}):")
    print(json.dumps(cases, ensure_ascii=False, indent=2))

def cmd_constraint(args) -> None:
    ctx = build_context()
    visit_date = tomorrow()

    with ctx.store.connection() as conn:
        row = conn.execute(
            """SELECT id AS visit_id FROM visits
               WHERE status IN ('cancelled', 'do_not_call') AND visit_date = %s
               ORDER BY id LIMIT 1""",
            (visit_date,),
        ).fetchone()
        occupied = conn.execute(
            """SELECT technician_id, slot, visit_id FROM final_schedule
               WHERE visit_date = %s AND status <> 'cancelled' AND slot = '09:00-11:00'
               ORDER BY technician_id LIMIT 1""",
            (visit_date,),
        ).fetchone()
    if not row or not occupied:
        print("Run the demo first (`python -m fixflow.cli demo`) so there is a released visit to test with.")
        return
    print(f"Attempting to double-book {occupied['technician_id']} {occupied['slot']} "
          f"(currently held by {occupied['visit_id']}) with released visit {row['visit_id']} ...")
    try:
        with ctx.store.connection() as conn:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO final_schedule (visit_id, technician_id, visit_date, slot, status)
                       VALUES (%s, %s, %s, %s, 'scheduled')""",
                    (row["visit_id"], occupied["technician_id"], visit_date, occupied["slot"]),
                )
        print("UNEXPECTED: the duplicate booking was accepted!")
    except psycopg.errors.UniqueViolation as exc:
        print(f"BLOCKED by PostgreSQL: {exc.diag.message_primary}")
        print(f"constraint: {exc.diag.constraint_name}")

def cmd_demo(args) -> None:
    ctx = build_context()
    print("\n### 1) Reset + seed PostgreSQL & MongoDB")
    reset_database(ctx)
    print("    seeded: 3 technicians, 14 customers, 10 booked visits, 4 waiting-list customers, 12-slot grid")
    print("\n### 2) Run tomorrow's confirmation campaign (LangGraph)")
    result = run_batch(ctx, run_name="batch-run")
    print_run(ctx, result, show_transcripts=not args.no_transcripts)
    print("\n### 3) RAG checks (answerable vs. not in FAQ/price list)")
    for q in ("Do you charge a visiting fee?", "How much will the repair cost?"):
        answer, debug = ctx.rag.answer(q)
        print(f"    Q: {q}\n       grounded={answer.grounded} → {answer.answer}")
    print("\n### 4) PostgreSQL: same technician slot cannot be booked twice")
    cmd_constraint(args)
    print("\n### 5) MongoDB: saved document + query for cases sent to a human")
    doc = ctx.mongo.find_one("call_transcripts", {"run_id": result.run_id, "visit_id": "V05"})
    if doc:
        print(f"    db.call_transcripts.findOne({{run_id: '{result.run_id}', visit_id: 'V05'}}) → {len(doc['turns'])} turns, outcome={doc['final_outcome']}")
    cases = ctx.mongo.human_handoff_cases(result.run_id)
    print(f"    db.decision_logs.find({{human_handoff: true}}) → {len(cases)} cases")
    for c in cases:
        print(f"      {c['visit_id']} {c['customer_name']:15s} {c['human_priority']:6s} {c['action']:20s} {c['reason']}")

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m fixflow.cli", description="FixFlow HomeCare voice-agent demo")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-db", help="(Re)create the PostgreSQL schema + seed mock data and reset MongoDB")
    p.set_defaults(func=cmd_init_db)

    p = sub.add_parser("run", help="Run the full 10-customer batch on the current database")
    p.add_argument("--run-name", default="batch-run")
    p.add_argument("--interactive", action="store_true", help="Type customer replies yourself (telephony simulation)")
    p.add_argument("--no-waitlist", action="store_true", help="Skip waiting-list allocation in the decision agent")
    p.add_argument("--no-transcripts", action="store_true", help="Print only decisions, schedule and human tasks")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("run-case", help="Run one scenario in isolation (used for LangSmith traces)")
    p.add_argument("case", type=int, choices=range(1, 11))
    p.add_argument("--run-name", default=None)
    p.add_argument("--interactive", action="store_true", help="Type the customer's keypad presses / replies yourself")
    p.add_argument("--no-transcripts", action="store_true")
    p.set_defaults(func=cmd_run_case)

    p = sub.add_parser("ask", help="Ask the RAG agent a question")
    p.add_argument("question")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("schedule", help="Print tomorrow's schedule by technician (demo SQL query)")
    p.set_defaults(func=cmd_schedule)

    p = sub.add_parser("human-cases", help="Query MongoDB for cases sent to a human")
    p.add_argument("--run-id", default=None)
    p.set_defaults(func=cmd_human_cases)

    p = sub.add_parser("constraint", help="Show that PostgreSQL blocks a duplicate technician-slot booking")
    p.set_defaults(func=cmd_constraint)

    p = sub.add_parser("demo", help="Reset everything and run the complete demo end to end")
    p.add_argument("--no-transcripts", action="store_true")
    p.set_defaults(func=cmd_demo)
    return parser

def main(argv: list[str] | None = None) -> None:
    _utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)

if __name__ == "__main__":
    main()
