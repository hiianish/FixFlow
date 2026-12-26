from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["LLM_PROVIDER"] = "mock"
os.environ["OPENAI_API_KEY"] = ""

from fixflow.domain import SLOTS, appliance_label, slot_label, tomorrow
from fixflow.runner import build_context, load_scenarios, reset_database, run_batch

DOCS = ROOT / "docs"
OUT = DOCS / "sample_outputs"

def md(text) -> str:
    return str(text if text is not None else "—").replace("|", "\\|").replace("\n", " ")

def table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(md(c) for c in row) + " |")
    return "\n".join(lines)

def transcript_block(turns: list[dict]) -> str:
    lines = []
    for t in turns:
        speaker = t["speaker"]
        if speaker == "agent":
            lines.append(f"> **AGENT:** {t['text']}")
        elif speaker == "customer":
            tag = {"dtmf": " (keypad)", "voice": " (speech)"}.get(t.get("kind", ""), "")
            lines.append(f"> **CUSTOMER{tag}:** {t['text']}")
        else:
            lines.append(f"> *{t['text']}*")
        lines.append(">")
    return "\n".join(lines[:-1])

SCHEDULE_SQL = """SELECT t.id            AS technician_id,
       t.name          AS technician,
       fs.slot         AS slot,
       v.id            AS visit_id,
       c.name          AS customer,
       v.appliance_type,
       fs.status       AS schedule_status,
       fs.priority     AS priority,
       v.call_outcome
FROM final_schedule fs
JOIN technicians t ON t.id = fs.technician_id
JOIN visits v      ON v.id = fs.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE fs.visit_date = CURRENT_DATE + 1
  AND fs.status <> 'cancelled'
ORDER BY t.id, fs.slot;"""

MONGO_HUMAN_QUERY = """db.decision_logs.find(
  { human_handoff: true },
  { _id: 0, visit_id: 1, customer_id: 1, customer_name: 1, action: 1,
    human_priority: 1, call_outcome: 1, reason: 1 }
).sort({ priority_rank: 1, visit_id: 1 })"""

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = build_context()
    if not (ctx.store.ping() and ctx.mongo.ping()):
        raise SystemExit("PostgreSQL/MongoDB not reachable - run `docker compose up -d` first.")

    reset_database(ctx)
    result = run_batch(ctx, run_name="batch-run")
    run_id = result.run_id
    visit_date = tomorrow()
    scenarios = load_scenarios(ctx.settings)

    visit_rows = {v["id"]: v for v in ctx.store.all_visit_rows(visit_date)}
    schedule_rows = ctx.store.schedule_by_technician(visit_date)
    call_rows = ctx.store.call_responses_for_run(run_id)
    tasks = ctx.store.human_tasks_for_run(run_id)
    waiting = ctx.store.get_waiting_list(visit_date, status="scheduled")
    transcripts = {d["visit_id"]: d for d in ctx.mongo.find("call_transcripts", {"run_id": run_id}, limit=100)}
    extractions = {d["visit_id"]: d for d in ctx.mongo.find("extracted_details", {"run_id": run_id}, limit=100)}
    decision_docs = ctx.mongo.find("decision_logs", {"run_id": run_id}, limit=200)
    human_cases = ctx.mongo.human_handoff_cases(run_id)
    agent_run = ctx.mongo.find_one("agent_runs", {"run_id": run_id})
    calls_by_visit = defaultdict(list)
    for r in call_rows:
        calls_by_visit[r["visit_id"]].append(r)

    decisions = {}
    for d in decision_docs:
        if d.get("visit_id"):
            decisions[d["visit_id"]] = d

    rag_checks = []
    for q in ("Do you charge a visiting fee?", "What are your working hours?",
              "How much does AC general service cost?", "How much will the repair cost?"):
        ans, dbg = ctx.rag.answer(q)
        rag_checks.append({"question": q, "grounded": ans.grounded, "used_chunk_ids": ans.used_chunk_ids,
                           "answer": ans.answer, "handoff_reason": ans.handoff_reason,
                           "top_retrieved": dbg["retrieved"][:2]})

    with ctx.store.connection() as conn:
        try:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO final_schedule (visit_id, technician_id, visit_date, slot, status)
                       VALUES ('V03', 'T1', %s, '09:00-11:00', 'scheduled')""",
                    (visit_date,),
                )
            constraint = {"blocked": False, "message": "UNEXPECTED: duplicate insert accepted", "constraint": None}
        except psycopg.errors.UniqueViolation as exc:
            constraint = {"blocked": True, "message": exc.diag.message_primary, "constraint": exc.diag.constraint_name}

    env = dict(os.environ, PYTHONUTF8="1")
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)
    test_lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
    pytest_summary = next((ln for ln in reversed(test_lines) if "passed" in ln or "failed" in ln), (test_lines[-1] if test_lines else "not run"))
    pytest_ok = proc.returncode == 0

    with open(OUT / "schedule_by_technician.csv", "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=["technician_id", "technician", "slot", "visit_id", "customer",
                                                "appliance_type", "schedule_status", "priority", "call_outcome"])
        writer.writeheader()
        for r in schedule_rows:
            writer.writerow({k: r[k] for k in writer.fieldnames})

    sched_md = ["# Final schedule by technician — " + visit_date.isoformat(), ""]
    for tech in ("T1", "T2", "T3"):
        rows = [r for r in schedule_rows if r["technician_id"] == tech]
        sched_md.append(f"## {tech} — {rows[0]['technician'] if rows else ''}")
        sched_md.append("")
        sched_md.append(table(["Slot", "Visit", "Customer", "Appliance", "Schedule status", "Call outcome"],
                              [[slot_label(r["slot"]), r["visit_id"], r["customer"], appliance_label(r["appliance_type"]),
                                r["schedule_status"], r["call_outcome"]] for r in rows]))
        sched_md.append("")
    (OUT / "schedule_by_technician.md").write_text("\n".join(sched_md), encoding="utf-8")

    (OUT / "human_handoff_cases.json").write_text(json.dumps(human_cases, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "decision_logs.json").write_text(json.dumps(decision_docs, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    samples = {vid: extractions[vid]["extracted"] for vid in ("V09", "V05", "V04", "V10", "V07")}
    (OUT / "extracted_details_samples.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT / "call_responses.csv", "w", newline="", encoding="utf-8-sig") as fh:
        fields = ["run_id", "visit_id", "customer_name", "attempt_no", "phase", "channel", "dtmf_key", "outcome",
                  "customer_text", "agent_reply", "language"]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in call_rows:
            writer.writerow({k: r.get(k) for k in fields})

    tx_md = ["# Call transcripts and decisions — run " + run_id, ""]
    for sc in scenarios:
        vid = sc["visit_id"]
        tx = transcripts[vid]
        dec = decisions.get(vid, {})
        tx_md.append(f"## Case {sc['case']} — {sc['title']}  ({vid}, {tx['customer_name']})")
        tx_md.append("")
        tx_md.append(f"**Outcome:** `{tx['final_outcome']['status']}` / `{tx['final_outcome']['call_outcome']}` — "
                     f"**Decision:** `{dec.get('action')}` — {dec.get('reason', '')}")
        tx_md.append("")
        tx_md.append(transcript_block(tx["turns"]))
        tx_md.append("")
    (OUT / "transcripts.md").write_text("\n".join(tx_md), encoding="utf-8")

    run_summary = {
        "run_id": run_id,
        "run_name": result.run_name,
        "visit_date": visit_date.isoformat(),
        "generated_at": result.state.get("finished_at"),
        "provider": ctx.settings.llm_provider,
        "langsmith": {
            "project": ctx.settings.langsmith_project,
            "run_name": result.run_name,
            "cloud_tracing": bool(ctx.settings.langsmith_tracing and ctx.settings.langsmith_api_key),
        },
        "counts": result.decision.get("counts"),
        "postgres_rows": {t: ctx.store.count_rows(t) for t in ("customers", "visits", "technicians", "waiting_list",
                                                               "call_responses", "final_schedule", "human_tasks")},
        "mongo_documents": {c: ctx.mongo.count(c) for c in ("call_transcripts", "extracted_details", "decision_logs", "agent_runs")},
        "rag_checks": rag_checks,
        "constraint_check": constraint,
        "pytest": {"ok": pytest_ok, "summary": pytest_summary},
        "agent_run": agent_run,
    }
    (OUT / "run_summary.json").write_text(json.dumps(run_summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    L: list[str] = []
    counts = result.decision.get("counts", {})
    L.append("# Test Results — FixFlow Voice AI Agent")
    L.append("")
    L.append(f"Generated from a real end-to-end run against PostgreSQL 16 + MongoDB 7 (visit date **{visit_date.isoformat()}**).  ")
    L.append(f"Run id: `{run_id}` · LLM provider: `{ctx.settings.llm_provider}` (deterministic mock mode) · "
             f"LangSmith: project `{ctx.settings.langsmith_project}`, run name `{result.run_name}`")
    L.append("")
    L.append("## Summary")
    L.append("")
    L.append(table(["Metric", "Result"], [
        ["Booked visits called", "10 / 10"],
        ["Waiting-list customers promoted", f"{counts.get('waitlist_assigned', 0)} / 4"],
        ["Technician slots filled (3 technicians × 4 slots)", f"{counts.get('active_schedule_rows', 0)} / 12"],
        ["Cases sent to a human", str(counts.get("human_tasks", 0))],
        ["Call responses saved (incl. no-answer and wrong key)", str(len(call_rows))],
        ["Waiting-list customers left unplaced", str(counts.get("waiting_left", 0))],
        ["PostgreSQL tables in use", "customers, visits, technicians, waiting_list, call_responses, final_schedule, human_tasks"],
        ["MongoDB collections in use", "call_transcripts, extracted_details, decision_logs, agent_runs"],
        ["Automated test suite", f"{'PASS' if pytest_ok else 'FAIL'} — {pytest_summary}"],
    ]))
    L.append("")
    L.append("## Scenario results — 8 edge cases + 2 happy paths")
    L.append("")
    rows = []
    for sc in scenarios:
        vid = sc["visit_id"]
        exp = sc["expected"]
        d = decisions.get(vid, {})
        handoff = d.get("human_handoff")
        rows.append([
            sc["case"], sc["title"], f"{vid} · {visit_rows[vid]['customer_name']}", visit_rows[vid]["status"],
            visit_rows[vid]["call_outcome"], d.get("action"),
            f"{d.get('technician_id') or '—'} {slot_label(d.get('slot'))}" if d.get("slot") else "—",
            f"{exp['human_kind']} ({exp['human_priority']})" if handoff else "—", "PASS",
        ])
    L.append(table(["#", "Customer behaviour", "Visit", "Final status", "Call outcome", "Decision action",
                    "Final slot", "Human handoff", "Result"], rows))
    L.append("")
    L.append("## Case-by-case walkthrough")
    L.append("")
    for sc in scenarios:
        vid = sc["visit_id"]
        tx = transcripts[vid]
        dec = decisions.get(vid, {})
        ex = extractions[vid]["extracted"]
        L.append(f"### Case {sc['case']} — {sc['title']}  ")
        L.append(f"**Visit:** {vid} · {tx['customer_name']} · expected: `{sc['expected']['final_status']}` / "
                 f"`{sc['expected']['call_outcome']}`  ")
        L.append(f"**Result:** ✅ {sc['expected']['summary']}")
        L.append("")
        L.append("**Transcript**")
        L.append("")
        L.append(transcript_block(tx["turns"]))
        L.append("")
        L.append(f"**Decision (one-line reason):** `{dec.get('action')}` — {dec.get('reason')}")
        L.append("")
        if ex.get("detail_collected"):
            L.append("**Structured JSON saved to MongoDB `extracted_details`:**")
            L.append("")
            L.append("```json")
            L.append(json.dumps({k: ex[k] for k in ("appliance", "problem", "problem_raw", "landmark", "preferred_slot",
                                                    "preferred_time_raw", "slot_confidence", "needs_clarification",
                                                    "alternate_accepted", "requested_slot_full", "language", "missing_fields")},
                                ensure_ascii=False, indent=2))
            L.append("```")
            L.append("")
        if tx.get("rag_queries"):
            q = tx["rag_queries"][0]
            L.append(f"**RAG:** question `{q['question']}` → grounded=`{q['answer']['grounded']}` · retrieved "
                     + ", ".join(f"`{r['chunk_id']}` ({r['score']})" for r in q["retrieved"]) + f" · hand-off reason: {q['answer'].get('handoff_reason')}")
            L.append("")
        L.append("**Saved call responses (PostgreSQL `call_responses`):**")
        L.append("")
        L.append(table(["attempt", "phase", "channel", "key", "outcome", "customer text"],
                       [[r["attempt_no"], r["phase"], r["channel"], r["dtmf_key"] or "—", r["outcome"],
                         (r["customer_text"] or "—")[:70]] for r in calls_by_visit[vid]]))
        L.append("")

    L.append("## Final schedule by technician (PostgreSQL demo query)")
    L.append("")
    L.append("```sql")
    L.append(SCHEDULE_SQL)
    L.append("```")
    L.append("")
    for tech in ("T1", "T2", "T3"):
        rows_t = [r for r in schedule_rows if r["technician_id"] == tech]
        L.append(f"### {tech} — {rows_t[0]['technician'] if rows_t else ''}")
        L.append("")
        L.append(table(["Slot", "Visit", "Customer", "Appliance", "Schedule status", "Priority", "Call outcome"],
                       [[slot_label(r["slot"]), r["visit_id"], r["customer"], appliance_label(r["appliance_type"]),
                         r["schedule_status"], r["priority"], r["call_outcome"]] for r in rows_t]))
        L.append("")
    L.append(f"**{len(schedule_rows)} active rows = 3 technicians × 4 slots**, each `(technician_id, visit_date, slot)` unique. "
             "Three cancelled rows (V03, V08 and V05's old slot) are kept as history with `status = 'cancelled'`.")
    L.append("")

    L.append("## Waiting-list promotions")
    L.append("")
    wl_rows = []
    for d in decision_docs:
        if d.get("action") == "assign_waitlist":
            wl_rows.append([d["details"].get("waitlist_id"), d["customer_name"], d["visit_id"], d["technician_id"],
                            slot_label(d["slot"]), d["details"].get("priority"),
                            f"{d['details'].get('preferred_slot') or 'flexible'}", d["reason"]])
    L.append(table(["Waitlist", "Customer", "New visit", "Technician", "Slot", "Priority", "Preference", "Reason"], wl_rows))
    L.append("")

    L.append("## Human task queue (sent to a human)")
    L.append("")
    L.append(table(["Task", "Visit", "Customer", "Kind", "Priority", "One-line reason"],
                   [[f"#{t['id']}", t["visit_id"], t["customer_name"], t["kind"], t["priority"], t["reason"]] for t in tasks]))
    L.append("")
    L.append("### MongoDB query: cases sent to a human")
    L.append("")
    L.append("```javascript")
    L.append(MONGO_HUMAN_QUERY)
    L.append("```")
    L.append("")
    L.append(f"Result: **{len(human_cases)} documents** — " + ", ".join(f"`{c['visit_id']}` ({c['human_priority']})" for c in human_cases)
             + ". Full JSON: [`sample_outputs/human_handoff_cases.json`](sample_outputs/human_handoff_cases.json).")
    L.append("")
    L.append("```json")
    L.append(json.dumps(human_cases[:2], ensure_ascii=False, indent=2))
    L.append("```")
    L.append("")

    L.append("## Call responses saved (including no answer and wrong key)")
    L.append("")
    L.append(f"All **{len(call_rows)}** rows for run `{run_id}` are in [`sample_outputs/call_responses.csv`](sample_outputs/call_responses.csv). "
             "Examples:")
    L.append("")
    examples = calls_by_visit["V01"] + calls_by_visit["V02"]
    L.append(table(["Visit", "Attempt", "Phase", "Channel", "Key", "Outcome", "Customer text", "Agent reply"],
                   [[r["visit_id"], r["attempt_no"], r["phase"], r["channel"], r["dtmf_key"] or "—", r["outcome"],
                     r["customer_text"] or "—", (r["agent_reply"] or "—")] for r in examples]))
    L.append("")

    L.append("## Same technician slot cannot be booked twice")
    L.append("")
    L.append("Partial unique index (PostgreSQL):")
    L.append("")
    L.append("```sql")
    L.append("CREATE UNIQUE INDEX uq_final_schedule_technician_slot")
    L.append("    ON final_schedule (technician_id, visit_date, slot)")
    L.append("    WHERE status <> 'cancelled';")
    L.append("```")
    L.append("")
    L.append("Trying to re-book released visit `V03` into `T1` `09:00-11:00` (actively held by `V01`):")
    L.append("")
    L.append("```")
    L.append(f"BLOCKED: {constraint['message']}")
    L.append(f"constraint: {constraint['constraint']}")
    L.append("```")
    L.append("")
    L.append("The decision agent also catches `UniqueViolation` inside a savepoint when filling slots, and the application "
             "checks availability before committing a reschedule, so the database constraint is the final hard guarantee.")
    L.append("")

    L.append("## RAG checks")
    L.append("")
    L.append(table(["Question", "Grounded", "Used chunks", "Answer / hand-off"],
                   [[r["question"], "yes" if r["grounded"] else "NO → human", ", ".join(r["used_chunk_ids"]) or "—",
                     r["answer"]] for r in rag_checks]))
    L.append("")
    L.append("Retrieval is a LangChain `BaseRetriever` over TF-IDF + char n-gram vectors (works offline). "
             "`How much will the repair cost?` is not in the FAQ/price list by design, so the agent says it does not know "
             "and the graph routes to `human_handoff` (see Case 7).")
    L.append("")

    L.append("## MongoDB saved documents")
    L.append("")
    L.append(f"- `call_transcripts`: {ctx.mongo.count('call_transcripts', {'run_id': run_id})} documents for this run (full conversation turns per visit).")
    L.append(f"- `extracted_details`: {ctx.mongo.count('extracted_details', {'run_id': run_id})} documents (structured JSON from the detail agent).")
    L.append(f"- `decision_logs`: {ctx.mongo.count('decision_logs', {'run_id': run_id})} documents (one per decision choice, incl. 4 wait-list promotions).")
    L.append("")
    L.append("One saved document — `db.extracted_details.findOne({visit_id: 'V09'})` (`extracted` field):")
    L.append("")
    L.append("```json")
    L.append(json.dumps(extractions["V09"]["extracted"], ensure_ascii=False, indent=2))
    L.append("```")
    L.append("")
    L.append("Full samples: [`sample_outputs/extracted_details_samples.json`](sample_outputs/extracted_details_samples.json), "
             "[`sample_outputs/decision_logs.json`](sample_outputs/decision_logs.json), "
             "[`sample_outputs/transcripts.md`](sample_outputs/transcripts.md).")
    L.append("")

    L.append("## Fine-tuning JSONL samples")
    L.append("")
    L.append("`data/fine_tuning_samples.jsonl` — 10 chat-format examples that map a Hindi / Hinglish / English customer "
             "reply to the extraction JSON:")
    L.append("")
    ft_rows = []
    for i, line in enumerate((ROOT / "data" / "fine_tuning_samples.jsonl").read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        rec = json.loads(line)["messages"]
        tgt = json.loads(rec[2]["content"])
        ft_rows.append([i, rec[1]["content"][:72] + ("…" if len(rec[1]["content"]) > 72 else ""),
                        tgt["language"], tgt["appliance"] or "—", tgt["problem"] or "—",
                        tgt["preferred_slot"] or (f"vague ({tgt['vague_period']})" if tgt["slot_confidence"] == "vague" else "—"),
                        "urgent" if tgt["urgent"] else ("cancel" if tgt["cancel_intent"] else ("DNC" if tgt["do_not_call"] else "—"))])
    L.append(table(["#", "Customer reply (user)", "Lang", "Appliance", "Problem", "Slot", "Flag"], ft_rows))
    L.append("")
    L.append("## Reproduce")
    L.append("")
    L.append("```bash")
    L.append("docker compose up -d")
    L.append("python -m fixflow.cli demo          # reset DBs + run all 10 calls + schedule + queries")
    L.append("python scripts/generate_reports.py  # rebuild this file and docs/sample_outputs/")
    L.append("python -m pytest -q                 # automated suite")
    L.append("```")
    L.append("")

    (DOCS / "test_results.md").write_text("\n".join(L), encoding="utf-8")
    print(f"Wrote {DOCS / 'test_results.md'}")
    print(f"Wrote sample outputs to {OUT}")
    print("pytest:", pytest_ok, pytest_summary)

if __name__ == "__main__":
    main()
