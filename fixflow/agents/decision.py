from __future__ import annotations

import json
import time
from copy import deepcopy
from datetime import date
from typing import Any

import psycopg

from ..context import AppContext
from ..domain import LANGUAGE_LABELS, slot_label
from ..tracing import new_event

PRIORITY_RANK = {"urgent": 0, "high": 1, "normal": 2, "low": 3}

class DecisionAgent:
    node_name = "decision_agent"

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.store = ctx.store
        self.mongo = ctx.mongo

    def run(
        self,
        outcomes: list[dict[str, Any]],
        *,
        allocate_waitlist: bool,
        run_id: str,
        run_name: str,
        trace_id: str | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        store = self.store
        started = time.perf_counter()
        events: list[dict[str, Any]] = []
        outcomes = deepcopy(outcomes)
        visit_date = date.fromisoformat(outcomes[0]["visit_date"]) if outcomes else date.today()
        released: dict[str, dict[str, Any]] = {}
        waitlist_logs: list[dict[str, Any]] = []
        waitlist_tasks: list[dict[str, Any]] = []
        waitlist_summary: list[dict[str, Any]] = []

        with store.connection() as conn:

            for o in outcomes:
                if o["status"] not in {"cancelled", "rescheduled", "do_not_call"}:
                    continue
                row = store.get_active_schedule_row(o["visit_id"], conn=conn)
                if row:
                    store.cancel_schedule_row(conn, row["id"], note=f"released by decision agent ({o['call_outcome']})")
                    released[o["visit_id"]] = row

            for o in outcomes:
                if o["status"] != "rescheduled":
                    continue
                fields = o.get("detail_fields") or {}
                old = released.get(o["visit_id"]) or {}
                target_slot = fields.get("preferred_slot") or o.get("initial_slot")
                preferred_tech = old.get("technician_id") or o.get("technician_id")
                tech = store.choose_technician(
                    visit_date, target_slot, preferred_technician=preferred_tech,
                    exclude_visit_id=o["visit_id"], conn=conn,
                )
                if tech is None:

                    restore_tech = None
                    if old:
                        restore_tech = store.choose_technician(
                            visit_date, old["slot"], preferred_technician=preferred_tech,
                            exclude_visit_id=o["visit_id"], conn=conn,
                        )
                        if restore_tech:
                            store.insert_schedule_row(
                                conn, visit_id=o["visit_id"], technician_id=restore_tech, visit_date=visit_date,
                                slot=old["slot"], status="pending_human", priority="normal",
                                note="reschedule target unavailable at decision time; original slot held",
                            )
                    o["status"] = "pending_human"
                    o["call_outcome"] = "slot_unavailable"
                    o["priority"] = "normal"
                    o["handoff"] = {
                        "kind": "slot_unavailable",
                        "priority": "normal",
                        "reason": (
                            f"Slot {slot_label(target_slot)} was taken before the schedule was built — human to "
                            f"re-offer another slot; original slot {restore_tech or 'n/a'} {slot_label(old.get('slot'))} is held."
                        ),
                        "customer_message": None,
                        "payload": {"target_slot": target_slot},
                    }
                    store.update_visit_after_call(
                        o["visit_id"], status="pending_human", call_outcome="slot_unavailable", priority="normal", conn=conn
                    )
                    continue
                store.insert_schedule_row(
                    conn, visit_id=o["visit_id"], technician_id=tech, visit_date=visit_date, slot=target_slot,
                    status="rescheduled", priority=o.get("priority", "normal"),
                    note=f"rescheduled from {old.get('technician_id')} {old.get('slot')} to {tech} {target_slot}",
                )

            kept_map = {"confirmed": "confirmed", "unconfirmed": "unconfirmed", "urgent_escalated": "urgent", "pending_human": "pending_human"}
            for o in outcomes:
                if o["status"] not in kept_map:
                    continue
                row = store.get_active_schedule_row(o["visit_id"], conn=conn)
                if row:
                    store.update_schedule_row(
                        conn, row["id"], status=kept_map[o["status"]], priority=o.get("priority", "normal"),
                        note=f"decision: {o['call_outcome']}",
                    )

            if allocate_waitlist:
                waiting = store.get_waiting_list(visit_date, "waiting", conn=conn)
                for w in waiting:
                    free = store.open_slots(visit_date, conn=conn)
                    if w["flexible"] or not w["preferred_slot"]:
                        chosen = free[0] if free else None
                    else:
                        matching = [f for f in free if f["slot"] == w["preferred_slot"]]
                        chosen = matching[0] if matching else None

                    if chosen is None:
                        reason = (
                            f"No open slot matches waiting-list customer {w['customer_name']} "
                            f"(priority {w['priority']}, prefers "
                            f"{slot_label(w['preferred_slot']) if w['preferred_slot'] else 'any slot'}) — still waiting; "
                            "human to call with the next opening."
                        )
                        waitlist_logs.append({
                            "run_id": run_id, "run_name": run_name, "visit_id": None,
                            "customer_id": w["customer_id"], "customer_name": w["customer_name"],
                            "agent": "decision_agent", "action": "waitlist_unplaced",
                            "call_outcome": None, "final_status": "waiting", "technician_id": None, "slot": None,
                            "human_handoff": True, "human_priority": "normal", "priority_rank": PRIORITY_RANK["normal"],
                            "reason": reason, "trace_id": trace_id or run_id,
                            "details": {"waitlist_id": w["id"], "priority": w["priority"],
                                        "preferred_slot": w["preferred_slot"], "flexible": w["flexible"]},
                        })
                        task_id = store.insert_human_task(
                            conn,
                            {
                                "run_id": run_id, "visit_id": None, "customer_id": w["customer_id"],
                                "kind": "waitlist_unplaced", "priority": "normal", "reason": reason,
                                "payload": {"waitlist_id": w["id"], "trace_id": trace_id or run_id},
                            },
                        )
                        waitlist_tasks.append({
                            "task_id": task_id, "visit_id": None, "customer_id": w["customer_id"],
                            "customer_name": w["customer_name"], "kind": "waitlist_unplaced",
                            "priority": "normal", "reason": reason,
                        })
                        continue

                    slot, tech = chosen["slot"], chosen["technician_id"]
                    try:
                        with conn.transaction():
                            new_visit_id = store.create_waitlist_visit(
                                conn, waitlist_row=w, visit_date=visit_date, slot=slot, technician_id=tech
                            )
                            store.insert_schedule_row(
                                conn, visit_id=new_visit_id, technician_id=tech, visit_date=visit_date, slot=slot,
                                status="waitlist_scheduled", priority="normal",
                                note=f"promoted from waiting list {w['id']}",
                            )
                    except psycopg.errors.UniqueViolation:

                        continue

                    pref_txt = (
                        "flexible — accepts any open slot"
                        if w["flexible"] or not w["preferred_slot"]
                        else f"prefers {slot_label(w['preferred_slot'])}"
                    )
                    reason = (
                        f"Open slot {tech} {slot_label(slot)} filled from the waiting list: {w['customer_name']} "
                        f"(priority {w['priority']}, {pref_txt})."
                    )
                    waitlist_logs.append({
                        "run_id": run_id, "run_name": run_name, "visit_id": new_visit_id,
                        "customer_id": w["customer_id"], "customer_name": w["customer_name"],
                        "agent": "decision_agent", "action": "assign_waitlist", "call_outcome": "waitlist_assigned",
                        "final_status": "waitlist_scheduled", "technician_id": tech, "slot": slot,
                        "human_handoff": False, "human_priority": None, "priority_rank": 9,
                        "reason": reason, "trace_id": trace_id or run_id,
                        "details": {"waitlist_id": w["id"], "priority": w["priority"],
                                    "preferred_slot": w["preferred_slot"], "flexible": w["flexible"],
                                    "appliance_type": w["appliance_type"], "reported_issue": w["reported_issue"]},
                    })
                    waitlist_summary.append({
                        "waitlist_id": w["id"], "customer_name": w["customer_name"], "visit_id": new_visit_id,
                        "technician_id": tech, "slot": slot, "priority": w["priority"], "reason": reason,
                    })

                for free_row in store.open_slots(visit_date, conn=conn):
                    waitlist_logs.append({
                        "run_id": run_id, "run_name": run_name, "visit_id": None, "customer_id": None,
                        "customer_name": None, "agent": "decision_agent", "action": "leave_open",
                        "call_outcome": None, "final_status": "open", "technician_id": free_row["technician_id"],
                        "slot": free_row["slot"], "human_handoff": False, "human_priority": None,
                        "priority_rank": 9, "trace_id": trace_id or run_id,
                        "reason": f"Slot {free_row['technician_id']} {slot_label(free_row['slot'])} left open — no waiting-list customer left to place.",
                        "details": {},
                    })

            logs: list[dict[str, Any]] = []
            task_summaries: list[dict[str, Any]] = []
            for o in outcomes:
                vid = o["visit_id"]
                handoff = o.get("handoff")
                active = store.get_active_schedule_row(vid, conn=conn)
                action, human, prio, reason = self._describe(o, released.get(vid), active)
                task_id = None
                if handoff:
                    payload = {
                        "call_outcome": o["call_outcome"],
                        "detail_fields": o.get("detail_fields") or {},
                        "quote": (handoff.get("payload") or {}),
                        "trace_id": trace_id or run_id,
                    }
                    task_id = store.insert_human_task(
                        conn,
                        {
                            "run_id": run_id, "visit_id": vid, "customer_id": o["customer_id"],
                            "kind": handoff["kind"], "priority": handoff["priority"],
                            "reason": handoff["reason"], "payload": payload,
                        },
                    )
                    task_summaries.append({
                        "task_id": task_id, "visit_id": vid, "customer_id": o["customer_id"],
                        "customer_name": o.get("customer_name"), "kind": handoff["kind"],
                        "priority": handoff["priority"], "reason": handoff["reason"],
                    })
                live = active if active and active["status"] != "cancelled" else None
                logs.append({
                    "run_id": run_id, "run_name": run_name, "visit_id": vid,
                    "customer_id": o["customer_id"], "customer_name": o.get("customer_name"),
                    "agent": "decision_agent", "action": action, "call_outcome": o["call_outcome"],
                    "final_status": o["status"], "technician_id": live["technician_id"] if live else None,
                    "slot": live["slot"] if live else None, "schedule_status": live["status"] if live else None,
                    "human_handoff": bool(human), "human_priority": prio if human else None,
                    "priority_rank": PRIORITY_RANK.get(prio, 9) if human else 9,
                    "reason": reason, "trace_id": trace_id or run_id,
                    "details": {
                        "appliance": (o.get("detail_fields") or {}).get("appliance") or o.get("appliance_type"),
                        "preferred_slot": (o.get("detail_fields") or {}).get("preferred_slot"),
                        "language": (o.get("detail_fields") or {}).get("language"),
                        "human_task_id": task_id,
                    },
                })

            all_logs = logs + waitlist_logs
            task_summaries.extend(waitlist_tasks)
            schedule = store.schedule_by_technician(visit_date, conn=conn)
            remaining_open = store.open_slots(visit_date, conn=conn)

        self.mongo.save_decision_logs(all_logs)

        for log in logs:
            events.append(
                new_event(
                    node=self.node_name, step="decision", visit_id=log["visit_id"],
                    inputs={"call_outcome": log["call_outcome"], "final_status": log["final_status"]},
                    outputs={"action": log["action"], "technician_id": log["technician_id"], "slot": log["slot"],
                             "human_handoff": log["human_handoff"], "reason": log["reason"]},
                    provider="policy-rules",
                )
            )
        for log in waitlist_logs:
            if log["action"] == "assign_waitlist":
                events.append(
                    new_event(
                        node=self.node_name, step="waitlist_assign", visit_id=log["visit_id"],
                        inputs={"waitlist_customer": log["customer_name"], "slot": log["slot"]},
                        outputs={"technician_id": log["technician_id"], "visit_id": log["visit_id"], "reason": log["reason"]},
                        provider="policy-rules",
                    )
                )
        summary = {
            "visit_date": visit_date.isoformat(),
            "decisions": logs,
            "waitlist_assignments": waitlist_summary,
            "human_tasks": task_summaries,
            "schedule": schedule,
            "open_slots": remaining_open,
            "counts": {
                "active_schedule_rows": len(schedule),
                "visits_processed": len(outcomes),
                "human_tasks": len(task_summaries),
                "waitlist_assigned": len(waitlist_summary),
                "waiting_left": sum(1 for w in waitlist_logs if w["action"] == "waitlist_unplaced"),
            },
        }
        events.append(
            new_event(
                node=self.node_name, step="schedule_built", inputs={"outcomes": len(outcomes), "waitlist_enabled": allocate_waitlist},
                outputs={"counts": summary["counts"], "open_slots": remaining_open},
                provider="policy-rules", started=started,
            )
        )
        return summary, events

    @staticmethod
    def _describe(o: dict[str, Any], old_row: dict[str, Any] | None, active_row: dict[str, Any] | None):
        status = o["status"]
        call_outcome = o["call_outcome"]
        handoff = o.get("handoff")
        fields = o.get("detail_fields") or {}
        live_tech = active_row["technician_id"] if active_row else None
        live_slot = active_row["slot"] if active_row else None
        old_tech = old_row["technician_id"] if old_row else live_tech
        old_slot = old_row["slot"] if old_row else live_slot

        if handoff:
            action = {
                "unconfirmed": "hold_and_escalate",
                "urgent_escalated": "escalate_human",
                "pending_human": "escalate_human",
                "do_not_call": "cancel_and_dnc",
            }.get(status, "escalate_human")
            return action, True, handoff.get("priority", "normal"), handoff["reason"]

        if status == "confirmed":
            language = LANGUAGE_LABELS.get(fields.get("language") or o.get("language") or "en", "English")
            return (
                "keep_confirmed", False, None,
                f"Confirmed with complete details in {language} — visit kept with {live_tech} in {slot_label(live_slot)}.",
            )

        if status == "rescheduled":
            requested_full = fields.get("requested_slot_full")
            if fields.get("alternate_accepted") and requested_full:
                same = " (same technician)" if live_tech == old_tech else ""
                return (
                    "reschedule", False, None,
                    f"Requested {slot_label(requested_full)} was full (3/3 technicians booked); customer accepted "
                    f"alternate {slot_label(live_slot)} — moved from {slot_label(old_slot)} to {slot_label(live_slot)} "
                    f"with {live_tech}{same}; slot {old_tech} {slot_label(old_slot)} released.",
                )
            return (
                "reschedule", False, None,
                f"Rescheduled from {old_tech} {slot_label(old_slot)} to {live_tech} {slot_label(live_slot)}; the old slot was released.",
            )

        if status == "cancelled":
            if call_outcome == "cancelled_after_confirm":
                return (
                    "release_slot", False, None,
                    f"Customer pressed 1 to confirm and then said they will not be home — visit cancelled after "
                    f"confirmation; slot {old_tech} {slot_label(old_slot)} released to the waiting list.",
                )
            return (
                "release_slot", False, None,
                f"Customer pressed 2 to cancel — visit cancelled; slot {old_tech} {slot_label(old_slot)} released to the waiting list.",
            )

        return "escalate_human", True, "normal", f"Unhandled state '{status}' — routed to a human."
