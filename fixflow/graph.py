from __future__ import annotations

import operator
import time
from copy import deepcopy
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from .agents.calling import CallingAgent
from .agents.common import add_turn
from .agents.decision import DecisionAgent
from .agents.detail import DetailAgent, empty_detail_fields
from .agents.knowledge import HumanHandoff, RagAgent
from .context import AppContext
from .db.postgres import PostgresStore
from .domain import utcnow_iso
from .tracing import new_event

class GraphState(TypedDict, total=False):
    run_id: str
    run_name: str
    queue: list[str]
    current: dict[str, Any]
    scripts: dict[str, dict[str, Any]]
    interactive: bool
    allocate_waitlist: bool
    outcomes: Annotated[list[dict[str, Any]], operator.add]
    trace_events: Annotated[list[dict[str, Any]], operator.add]
    decision_summary: dict[str, Any] | None

def new_current(bundle: dict[str, Any], script: dict[str, Any], *, suppressed_dnc: bool = False) -> dict[str, Any]:
    schedule = bundle.get("schedule") or {}
    c: dict[str, Any] = {
        "visit": bundle,
        "visit_id": bundle["visit_id"],
        "customer_id": bundle["customer_id"],
        "call_inputs": deepcopy(script.get("call_inputs", [])),
        "detail_inputs": deepcopy(script.get("detail_inputs", [])),
        "call_attempt": 0,
        "invalid_attempts": 0,
        "menu_outcome": None,
        "detail_fields": empty_detail_fields(),
        "detail_started": False,
        "detail_resume_after_rag": False,
        "detail_language": None,
        "detail_turns": [],
        "last_question_field": None,
        "pending_question": None,
        "rag_return_to": None,
        "call_resume_after_rag": False,
        "rag_queries": [],
        "transcript": [],
        "call_responses": [],
        "handoff": None,
        "outcome_status": None,
        "outcome_call_outcome": None,
        "outcome_priority": "normal",
        "next_route": None,
        "suppress_call": suppressed_dnc,
    }
    if suppressed_dnc:
        tech = schedule.get("technician_id") or "—"
        slot = schedule.get("slot") or bundle.get("initial_slot")
        from .domain import slot_label

        c["outcome_status"] = "do_not_call"
        c["outcome_call_outcome"] = "suppressed_dnc"
        c["handoff"] = {
            "kind": "do_not_call_review",
            "priority": "normal",
            "reason": (
                f"Customer is already on the do-not-call list — no call made; visit cancelled and slot {tech} "
                f"{slot_label(slot)} released; compliance review queued."
            ),
            "customer_message": None,
            "payload": {"suppressed_before_call": True},
        }
        add_turn(c, "system", "(Call skipped: number is on the do-not-call list.)", "dnc")
    return c

class FixFlowWorkflow:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.calling = CallingAgent(ctx)
        self.detail = DetailAgent(ctx)
        self.rag = RagAgent(ctx)
        self.handoff = HumanHandoff()
        self.decision = DecisionAgent(ctx)
        self.app = self._build()

    def _build(self):
        builder = StateGraph(GraphState)
        builder.add_node("load_next_visit", self.load_next_visit)
        builder.add_node("calling_agent", self.calling_agent)
        builder.add_node("detail_agent", self.detail_agent)
        builder.add_node("rag_agent", self.rag_agent)
        builder.add_node("human_handoff", self.human_handoff)
        builder.add_node("finalize_visit", self.finalize_visit)
        builder.add_node("decision_agent", self.decision_agent)

        builder.add_edge(START, "load_next_visit")
        builder.add_conditional_edges(
            "load_next_visit",
            self._route_after_load,
            {"calling_agent": "calling_agent", "finalize_visit": "finalize_visit"},
        )
        builder.add_conditional_edges(
            "calling_agent",
            self._route_from_current,
            {
                "calling_agent": "calling_agent",
                "detail_agent": "detail_agent",
                "rag_agent": "rag_agent",
                "human_handoff": "human_handoff",
                "finalize_visit": "finalize_visit",
            },
        )
        builder.add_conditional_edges(
            "detail_agent",
            self._route_from_current,
            {"rag_agent": "rag_agent", "human_handoff": "human_handoff", "finalize_visit": "finalize_visit"},
        )
        builder.add_conditional_edges(
            "rag_agent",
            self._route_from_current,
            {"calling_agent": "calling_agent", "detail_agent": "detail_agent", "human_handoff": "human_handoff"},
        )
        builder.add_edge("human_handoff", "finalize_visit")
        builder.add_conditional_edges(
            "finalize_visit",
            self._route_after_finalize,
            {"load_next_visit": "load_next_visit", "decision_agent": "decision_agent"},
        )
        builder.add_edge("decision_agent", END)
        return builder.compile(checkpointer=MemorySaver())

    @staticmethod
    def _route_after_load(state: GraphState) -> str:
        return "finalize_visit" if state["current"].get("suppress_call") else "calling_agent"

    @staticmethod
    def _route_from_current(state: GraphState) -> str:
        return state["current"].get("next_route") or "finalize_visit"

    @staticmethod
    def _route_after_finalize(state: GraphState) -> str:
        return "load_next_visit" if state.get("queue") else "decision_agent"

    def load_next_visit(self, state: GraphState) -> dict[str, Any]:
        queue = list(state.get("queue") or [])
        visit_id = queue.pop(0)
        bundle = self.ctx.store.get_visit_bundle(visit_id)
        if bundle is None:
            raise ValueError(f"Visit {visit_id} not found in PostgreSQL")
        script = (state.get("scripts") or {}).get(visit_id, {})
        suppressed = bool(bundle["customer"].get("do_not_call"))
        current = new_current(bundle, script, suppressed_dnc=suppressed)
        schedule = bundle.get("schedule") or {}
        event = new_event(
            node="load_next_visit",
            step="load_visit",
            visit_id=visit_id,
            inputs={"visit_id": visit_id},
            outputs={
                "customer": bundle["customer"]["name"],
                "slot": schedule.get("slot"),
                "technician_id": schedule.get("technician_id"),
                "status": bundle["status"],
                "do_not_call": suppressed,
                "queued_after": len(queue),
            },
            provider="postgres",
        )
        return {"queue": queue, "current": current, "trace_events": [event]}

    def calling_agent(self, state: GraphState) -> dict[str, Any]:
        current, events = self.calling.run(state["current"], bool(state.get("interactive")))
        return {"current": current, "trace_events": events}

    def detail_agent(self, state: GraphState) -> dict[str, Any]:
        current, events = self.detail.run(state["current"], bool(state.get("interactive")))
        return {"current": current, "trace_events": events}

    def rag_agent(self, state: GraphState) -> dict[str, Any]:
        current, events = self.rag.run(state["current"])
        return {"current": current, "trace_events": events}

    def human_handoff(self, state: GraphState) -> dict[str, Any]:
        current, events = self.handoff.run(state["current"])
        return {"current": current, "trace_events": events}

    def finalize_visit(self, state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        c = deepcopy(state["current"])
        visit = c["visit"]
        visit_id = c["visit_id"]
        customer_id = c["customer_id"]
        run_id = state["run_id"]
        run_name = state.get("run_name") or run_id
        store: PostgresStore = self.ctx.store
        mongo = self.ctx.mongo

        status = c.get("outcome_status") or "pending_human"
        call_outcome = c.get("outcome_call_outcome") or "incomplete_details"
        priority = c.get("outcome_priority") or "normal"
        fields = c["detail_fields"]
        language = c.get("detail_language")

        extracted = {
            "appliance": fields.get("appliance"),
            "problem": fields.get("problem"),
            "problem_raw": fields.get("problem_raw"),
            "landmark": fields.get("landmark"),
            "preferred_slot": fields.get("preferred_slot"),
            "preferred_time_raw": fields.get("preferred_time_raw"),
            "slot_confidence": fields.get("slot_confidence", "none"),
            "vague_period": fields.get("vague_period"),
            "clarify_attempted": bool(fields.get("clarify_attempted")),
            "alternate_accepted": bool(fields.get("alternate_accepted")),
            "requested_slot_full": fields.get("requested_slot_full"),
            "needs_clarification": bool(fields.get("needs_clarification")),
            "language": language,
            "missing_fields": DetailAgent._missing(fields),
            "detail_collected": bool(c.get("detail_started")),
        }

        with store.connection() as conn:
            for row in c["call_responses"]:
                store.insert_call_response(conn, {**row, "run_id": run_id, "trace_id": run_id})
            store.update_visit_after_call(
                visit_id,
                status=status,
                call_outcome=call_outcome,
                appliance_type=extracted["appliance"],
                reported_issue=extracted["problem"],
                landmark=extracted["landmark"],
                preferred_slot=extracted["preferred_slot"],
                language=language,
                priority=priority,
                conn=conn,
            )
            if status == "do_not_call":
                store.set_customer_do_not_call(customer_id, conn=conn)

        handoff = c.get("handoff")
        final_outcome = {
            "status": status,
            "call_outcome": call_outcome,
            "priority": priority,
            "menu_outcome": c.get("menu_outcome"),
            "human_handoff": bool(handoff),
            "handoff_kind": handoff.get("kind") if handoff else None,
        }
        mongo.save_transcript(
            {
                "run_id": run_id,
                "run_name": run_name,
                "trace_id": run_id,
                "visit_id": visit_id,
                "customer_id": customer_id,
                "customer_name": visit["customer"]["name"],
                "phone": visit["customer"]["phone"],
                "visit_date": visit["visit_date"],
                "language": language or "en",
                "turns": c["transcript"],
                "final_outcome": final_outcome,
                "rag_queries": c["rag_queries"],
            }
        )
        mongo.save_extraction(
            {
                "run_id": run_id,
                "run_name": run_name,
                "trace_id": run_id,
                "visit_id": visit_id,
                "customer_id": customer_id,
                "customer_name": visit["customer"]["name"],
                "extracted": extracted,
                "turns": c["detail_turns"],
                "rag_queries": c["rag_queries"],
            }
        )

        outcome = {
            "visit_id": visit_id,
            "customer_id": customer_id,
            "customer_name": visit["customer"]["name"],
            "visit_date": visit["visit_date"],
            "initial_slot": visit["initial_slot"],
            "technician_id": (visit.get("schedule") or {}).get("technician_id"),
            "appliance_type": extracted["appliance"] or visit.get("appliance_type"),
            "status": status,
            "call_outcome": call_outcome,
            "priority": priority,
            "menu_outcome": c.get("menu_outcome"),
            "language": language,
            "detail_fields": extracted,
            "handoff": handoff,
            "call_attempts": c.get("call_attempt"),
            "rag_queries": c["rag_queries"],
            "finished_at": utcnow_iso(),
        }
        event = new_event(
            node="finalize_visit",
            step="persist_visit",
            visit_id=visit_id,
            inputs={"status": status, "call_outcome": call_outcome},
            outputs={
                "visit_status": status,
                "call_outcome": call_outcome,
                "human_handoff": bool(handoff),
                "handoff_kind": handoff.get("kind") if handoff else None,
                "call_responses_saved": len(c["call_responses"]),
                "transcript_turns": len(c["transcript"]),
                "extracted": {k: extracted[k] for k in ("appliance", "problem", "landmark", "preferred_slot", "language")},
                "postgres": "visits + call_responses updated",
                "mongodb": "call_transcripts + extracted_details inserted",
            },
            provider="postgres+mongodb",
            started=started,
        )
        return {"outcomes": [outcome], "trace_events": [event]}

    def decision_agent(self, state: GraphState) -> dict[str, Any]:
        summary, events = self.decision.run(
            list(state.get("outcomes") or []),
            allocate_waitlist=bool(state.get("allocate_waitlist")),
            run_id=state["run_id"],
            run_name=state.get("run_name") or state["run_id"],
        )
        return {"decision_summary": summary, "trace_events": events}
