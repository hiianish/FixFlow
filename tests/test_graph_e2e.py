from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import psycopg
import pytest

from fixflow.domain import tomorrow
from fixflow.runner import reset_database, run_batch

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = json.loads((ROOT / "data" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]

@pytest.fixture(scope="module")
def batch(ctx):
    reset_database(ctx)
    return run_batch(ctx, run_name="pytest-batch")

def _outcome(batch, visit_id):
    return next(o for o in batch.outcomes if o["visit_id"] == visit_id)

@pytest.mark.parametrize("case", list(range(1, 11)))
def test_each_case_matches_expected_behaviour(batch, ctx, case):
    sc = SCENARIOS[case - 1]
    exp = sc["expected"]
    vid = sc["visit_id"]

    outcome = _outcome(batch, vid)
    visit = ctx.store.get_visit_bundle(vid)
    assert outcome["status"] == exp["final_status"] == visit["status"]
    assert outcome["call_outcome"] == exp["call_outcome"] == visit["call_outcome"]
    assert bool(outcome["handoff"]) is exp["human_handoff"]
    if exp["human_handoff"]:
        assert outcome["handoff"]["kind"] == exp["human_kind"]
        assert outcome["handoff"]["priority"] == exp["human_priority"]

    decision = batch.decision_for(vid)
    assert decision is not None
    assert decision["action"] == exp["action"]
    assert decision["reason"] and "\n" not in decision["reason"]
    assert decision["technician_id"] == exp["technician_id"]
    assert decision["slot"] == exp["slot"]

    row = ctx.store.get_active_schedule_row(vid)
    if exp["schedule_status"] == "cancelled":
        assert row is None
    else:
        assert row is not None
        assert row["status"] == exp["schedule_status"]
        assert row["technician_id"] == exp["technician_id"]
        assert row["slot"] == exp["slot"]

def test_call_responses_are_all_saved(batch, ctx):
    rows = ctx.store.call_responses_for_run(batch.run_id)
    by_visit = defaultdict(list)
    for row in rows:
        by_visit[row["visit_id"]].append(row)

    expected_counts = {"V01": 2, "V02": 3, "V03": 2, "V04": 5, "V05": 5, "V06": 2, "V07": 2, "V08": 1, "V09": 2, "V10": 2}
    assert {vid: len(rs) for vid, rs in by_visit.items()} == expected_counts

    assert [(r["dtmf_key"], r["outcome"]) for r in by_visit["V01"]] == [("7", "wrong_key"), ("7", "wrong_key")]
    assert all(r["phase"] == "menu" and r["channel"] == "dtmf" for r in by_visit["V01"])

    assert [r["outcome"] for r in by_visit["V02"]] == ["no_answer", "no_answer", "no_answer"]
    assert all(r["dtmf_key"] is None and r["phase"] == "menu" for r in by_visit["V02"])

    assert [r["outcome"] for r in by_visit["V03"]] == ["confirm", "cancel_reversal"]

    outcomes_v05 = [r["outcome"] for r in by_visit["V05"]]
    assert outcomes_v05[0] == "reschedule"
    assert "slot_full_offer" in outcomes_v05 and outcomes_v05[-1] == "slot_offer_accepted"

    assert [r["outcome"] for r in by_visit["V06"]] == ["confirm", "urgent_report"]
    assert [r["outcome"] for r in by_visit["V07"]] == ["confirm", "question"]
    assert [(r["outcome"], r["channel"]) for r in by_visit["V08"]] == [("do_not_call", "voice")]

    assert [r["outcome"] for r in by_visit["V09"]] == ["confirm", "details_provided"]
    assert by_visit["V09"][1]["language"] == "hi"

def test_final_schedule_has_12_unique_filled_slots(batch, ctx):
    rows = ctx.store.schedule_by_technician(tomorrow())
    expected = {
        ("T1", "09:00-11:00"): ("V01", "unconfirmed"),
        ("T1", "11:00-13:00"): ("V02", "unconfirmed"),
        ("T1", "14:00-16:00"): ("V11", "waitlist_scheduled"),
        ("T1", "16:00-18:00"): ("V04", "pending_human"),
        ("T2", "09:00-11:00"): ("V09", "confirmed"),
        ("T2", "11:00-13:00"): ("V06", "urgent"),
        ("T2", "14:00-16:00"): ("V05", "rescheduled"),
        ("T2", "16:00-18:00"): ("V13", "waitlist_scheduled"),
        ("T3", "09:00-11:00"): ("V10", "confirmed"),
        ("T3", "11:00-13:00"): ("V07", "pending_human"),
        ("T3", "14:00-16:00"): ("V12", "waitlist_scheduled"),
        ("T3", "16:00-18:00"): ("V14", "waitlist_scheduled"),
    }
    got = {(r["technician_id"], r["slot"]): (r["visit_id"], r["schedule_status"]) for r in rows}
    assert len(rows) == 12
    assert got == expected
    assert len({(r["technician_id"], r["slot"]) for r in rows}) == 12

def test_cancelled_rows_are_kept_as_history(batch, ctx):
    with ctx.store.connection() as conn:
        cancelled = conn.execute(
            "SELECT visit_id, technician_id, slot FROM final_schedule WHERE status = 'cancelled' ORDER BY visit_id"
        ).fetchall()
        v05_rows = conn.execute(
            "SELECT status FROM final_schedule WHERE visit_id = 'V05' ORDER BY id"
        ).fetchall()
    assert [(r["visit_id"], r["technician_id"], r["slot"]) for r in cancelled] == [
        ("V03", "T1", "14:00-16:00"),
        ("V05", "T2", "16:00-18:00"),
        ("V08", "T2", "14:00-16:00"),
    ]
    assert [r["status"] for r in v05_rows] == ["cancelled", "rescheduled"]

def test_waitlist_customers_are_promoted_in_priority_order(batch, ctx):
    expected = {
        "W01": ("C11", "V11", "T1", "14:00-16:00"),
        "W02": ("C12", "V12", "T3", "14:00-16:00"),
        "W03": ("C13", "V13", "T2", "16:00-18:00"),
        "W04": ("C14", "V14", "T3", "16:00-18:00"),
    }
    with ctx.store.connection() as conn:
        rows = conn.execute(
            """SELECT w.id, w.customer_id, w.status, w.converted_visit_id, fs.technician_id, fs.slot, v.source, v.status AS visit_status
               FROM waiting_list w
               JOIN visits v ON v.id = w.converted_visit_id
               JOIN final_schedule fs ON fs.visit_id = v.id AND fs.status <> 'cancelled'
               ORDER BY w.id"""
        ).fetchall()
    assert len(rows) == 4
    for row in rows:
        assert row["status"] == "scheduled"
        assert (row["customer_id"], row["converted_visit_id"], row["technician_id"], row["slot"]) == expected[row["id"]]
        assert row["source"] == "waitlist" and row["visit_status"] == "waitlist_scheduled"

def test_human_tasks_created(batch, ctx):
    tasks = ctx.store.human_tasks_for_run(batch.run_id)
    got = {(t["visit_id"], t["kind"], t["priority"]) for t in tasks}
    assert got == {
        ("V01", "unconfirmed_callback", "high"),
        ("V02", "unconfirmed_callback", "high"),
        ("V04", "unclear_details", "normal"),
        ("V06", "urgent_safety", "urgent"),
        ("V07", "unknown_answer", "normal"),
        ("V08", "do_not_call_review", "normal"),
    }
    assert len(tasks) == 6
    assert tasks[0]["visit_id"] == "V06"
    assert all(t["status"] == "open" for t in tasks)

def test_mongo_query_returns_exactly_the_human_handoff_cases(batch, ctx):
    cases = ctx.mongo.human_handoff_cases(batch.run_id)
    assert [c["visit_id"] for c in cases] == ["V06", "V01", "V02", "V04", "V07", "V08"]
    assert all(c["reason"] for c in cases)
    assert cases[0]["human_priority"] == "urgent"

def test_mongo_documents_saved(batch, ctx):
    run_id = batch.run_id
    assert ctx.mongo.count("call_transcripts", {"run_id": run_id}) == 10
    assert ctx.mongo.count("extracted_details", {"run_id": run_id}) == 10
    assert ctx.mongo.count("decision_logs", {"run_id": run_id}) == 14
    assert ctx.mongo.count("agent_runs", {"run_id": run_id}) == 1

    v09 = ctx.mongo.find_one("extracted_details", {"run_id": run_id, "visit_id": "V09"})
    ex = v09["extracted"]
    assert ex["appliance"] == "refrigerator"
    assert ex["problem"] == "not working properly"
    assert ex["landmark"] == "अंधेरी ईस्ट स्टेशन के पास"
    assert ex["preferred_slot"] == "09:00-11:00"
    assert ex["language"] == "hi" and ex["missing_fields"] == []
    assert len(v09["turns"]) == 1

    v05 = ctx.mongo.find_one("extracted_details", {"run_id": run_id, "visit_id": "V05"})["extracted"]
    assert v05["requested_slot_full"] == "09:00-11:00"
    assert v05["preferred_slot"] == "14:00-16:00"
    assert v05["alternate_accepted"] is True

    v04 = ctx.mongo.find_one("extracted_details", {"run_id": run_id, "visit_id": "V04"})["extracted"]
    assert v04["preferred_time_raw"] == "Come sometime after lunch, maybe"
    assert v04["slot_confidence"] == "vague" and v04["needs_clarification"] is True
    assert v04["preferred_slot"] is None

    v07 = ctx.mongo.find_one("call_transcripts", {"run_id": run_id, "visit_id": "V07"})
    assert v07["rag_queries"][0]["answer"]["grounded"] is False
    assert v07["final_outcome"]["handoff_kind"] == "unknown_answer"
    assert any("human colleague" in t["text"] for t in v07["turns"] if t["speaker"] == "agent")

    v08 = ctx.mongo.find_one("call_transcripts", {"run_id": run_id, "visit_id": "V08"})
    assert any("do-not-call list" in t["text"] for t in v08["turns"] if t["speaker"] == "agent")
    v09_tx = ctx.mongo.find_one("call_transcripts", {"run_id": run_id, "visit_id": "V09"})
    assert any("धन्यवाद" in t["text"] for t in v09_tx["turns"] if t["speaker"] == "agent")
    assert any(t["speaker"] == "customer" and "फ्रिज" in t["text"] for t in v09_tx["turns"])

    for doc in ctx.mongo.find("decision_logs", {"run_id": run_id}, limit=100):
        assert doc["reason"] and "\n" not in doc["reason"]

def test_do_not_call_customer_is_flagged_and_dnc_reason_recorded(batch, ctx):
    assert ctx.store.get_visit_bundle("V08")["customer"]["do_not_call"] is True
    assert ctx.store.get_visit_bundle("V08")["status"] == "do_not_call"
    decision = batch.decision_for("V08")
    assert decision["human_handoff"] is True and decision["action"] == "cancel_and_dnc"
    assert "do-not-call list" in decision["reason"]

def test_postgres_blocks_double_booking_a_technician_slot(batch, ctx):
    with ctx.store.connection() as conn:
        with pytest.raises(psycopg.errors.UniqueViolation) as excinfo:
            with conn.transaction():
                conn.execute(
                    """INSERT INTO final_schedule (visit_id, technician_id, visit_date, slot, status)
                       VALUES ('V03', 'T1', %s, '09:00-11:00', 'scheduled')""",
                    (tomorrow(),),
                )
        active = conn.execute(
            "SELECT count(*) AS n FROM final_schedule WHERE status <> 'cancelled'"
        ).fetchone()["n"]
    assert excinfo.value.diag.constraint_name == "uq_final_schedule_technician_slot"
    assert active == 12

def test_run_events_cover_all_agents_and_human_handoffs(batch):
    events = batch.state["trace_events"]
    nodes = {e["node"] for e in events}
    assert {"load_next_visit", "calling_agent", "detail_agent", "rag_agent", "human_handoff", "finalize_visit", "decision_agent"} <= nodes
    assert len(events) > 40
    detail_providers = {e["provider"] for e in events if e["node"] == "detail_agent" and e["step"] == "extract_turn"}
    assert detail_providers == {"deterministic-mock"}
    assert any(e["node"] == "rag_agent" and e["outputs"]["grounded"] is False for e in events)
    assert batch.decision["counts"]["active_schedule_rows"] == 12
