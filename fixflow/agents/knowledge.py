from __future__ import annotations

import time
from copy import deepcopy
from typing import Any

from ..context import AppContext
from ..domain import slot_label
from ..tracing import new_event
from .common import add_turn

class RagAgent:
    node_name = "rag_agent"

    def __init__(self, ctx: AppContext):
        self.ctx = ctx

    def run(self, current: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        c = deepcopy(current)
        question = c.get("pending_question") or ""
        started = time.perf_counter()
        answer, debug = self.ctx.rag.answer(question)
        c["rag_queries"].append(
            {"question": question, "answer": answer.model_dump(), "retrieved": debug["retrieved"]}
        )

        if answer.grounded:
            add_turn(c, "agent", answer.answer, "rag_answer")
            target = c.get("rag_return_to") or "detail_agent"
            if target == "calling_agent":
                c["call_resume_after_rag"] = True
            else:
                c["detail_resume_after_rag"] = True
            c["next_route"] = target
            c["pending_question"] = None
        else:
            schedule = c["visit"].get("schedule") or {}
            tech = schedule.get("technician_id") or "—"
            slot_lbl = slot_label(schedule.get("slot") or c["visit"].get("initial_slot"))
            c["handoff"] = {
                "kind": "unknown_answer",
                "priority": "normal",
                "reason": (
                    f'Question "{question}" is not answered by the FAQ or price list — passed to a human for a '
                    f"callback; slot {tech} {slot_lbl} is held."
                ),
                "customer_message": answer.answer,
                "payload": {"question": question, "retrieved": debug["retrieved"]},
            }
            c["outcome_status"] = "pending_human"
            c["outcome_call_outcome"] = "question_unanswered"
            c["outcome_priority"] = "normal"
            c["next_route"] = "human_handoff"

        event = new_event(
            node=self.node_name,
            step="rag_answer",
            visit_id=c["visit_id"],
            inputs={"question": question},
            outputs={"grounded": answer.grounded, "retrieved": debug["retrieved"], "answer": answer.model_dump()},
            prompt=debug["prompt"],
            provider=debug["provider"],
            started=started,
            status="fallback" if debug.get("fallback_used") else "ok",
            error=debug.get("error"),
        )
        return c, [event]

class HumanHandoff:

    node_name = "human_handoff"

    def run(self, current: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        c = deepcopy(current)
        started = time.perf_counter()
        handoff = c.get("handoff") or {
            "kind": "unclear_details",
            "priority": "normal",
            "reason": "Conversation needs human follow-up.",
            "customer_message": None,
            "payload": {},
        }
        message = handoff.get("customer_message")
        if message:
            last_agent = next((t for t in reversed(c["transcript"]) if t["speaker"] == "agent"), None)
            if not last_agent or last_agent["text"] != message:
                add_turn(c, "agent", message, "handoff")
        c["handoff"] = handoff
        c["next_route"] = "finalize_visit"
        event = new_event(
            node=self.node_name,
            step="handoff",
            visit_id=c["visit_id"],
            inputs={"outcome_status": c.get("outcome_status"), "call_outcome": c.get("outcome_call_outcome")},
            outputs={"handoff": {k: handoff.get(k) for k in ("kind", "priority", "reason", "customer_message")}},
            provider="policy",
            started=started,
        )
        return c, [event]
