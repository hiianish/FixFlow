from __future__ import annotations

import time
from copy import deepcopy
from typing import Any

from .. import messages
from ..context import AppContext
from ..domain import first_name, slot_label
from ..llm import StructuredChain, build_chat_model
from ..nlu import classify_call_voice, clean_text
from ..schemas import CallResponseAnalysis
from ..tracing import new_event
from .common import add_response, add_turn, next_call_input
from .prompts import CALL_MENU_PROMPT

MAX_CALL_ATTEMPTS = 3
MAX_INVALID_ATTEMPTS = 2

class CallingAgent:
    node_name = "calling_agent"

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.settings = ctx.settings
        self.chain = StructuredChain(
            name="calling_agent.menu_intent",
            prompt=CALL_MENU_PROMPT,
            schema=CallResponseAnalysis,
            mock_fn=lambda v: classify_call_voice(v["customer_text"]),
            settings=ctx.settings,
            model=build_chat_model(ctx.settings),
        )

    def run(self, current: dict[str, Any], interactive: bool) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        c = deepcopy(current)
        events: list[dict[str, Any]] = []
        visit = c["visit"]
        customer = visit["customer"]
        schedule = visit.get("schedule") or {}
        slot = schedule.get("slot") or visit["initial_slot"]
        tech = schedule.get("technician_id") or "—"
        slot_lbl = slot_label(slot)
        visit_summary = (
            f"{visit['visit_id']} | {customer['name']} | tomorrow {visit['visit_date']} | "
            f"slot {slot_lbl} | appliance {visit.get('appliance_type')} | issue {visit.get('reported_issue')}"
        )

        if c["call_attempt"] == 0:
            add_turn(
                c,
                "agent",
                messages.opening_line(first_name(customer["name"]), visit["visit_date"], slot),
                "menu",
            )
        elif c.pop("call_resume_after_rag", False):
            add_turn(c, "agent", messages.menu_reprompt(), "menu")
        elif c.get("menu_outcome") == "no_answer_retry":
            add_turn(
                c,
                "system",
                f"(Retrying call — attempt {c['call_attempt'] + 1} of {MAX_CALL_ATTEMPTS}…)",
                "retry",
            )

        inp = next_call_input(c, interactive)
        if inp is None:
            inp = {"type": "no_answer"}
        c["call_attempt"] += 1
        attempt = c["call_attempt"]
        itype = str(inp.get("type", "no_answer")).lower()
        started = time.perf_counter()
        prompt_meta: dict[str, Any] | None = None
        customer_text: str | None = None
        dtmf_key: str | None = None
        channel = "simulated"

        if itype == "no_answer":
            add_turn(c, "system", f"(No answer on attempt {attempt} of {MAX_CALL_ATTEMPTS})", "no_answer")
            add_response(c, phase="menu", outcome="no_answer", channel="simulated")
            if attempt >= MAX_CALL_ATTEMPTS:
                c["menu_outcome"] = "no_answer"
                c["outcome_status"] = "unconfirmed"
                c["outcome_call_outcome"] = "no_answer"
                c["outcome_priority"] = "high"
                c["handoff"] = {
                    "kind": "unconfirmed_callback",
                    "priority": "high",
                    "reason": (
                        f"No answer on {MAX_CALL_ATTEMPTS} call attempts — visit is unconfirmed; human to call back "
                        f"before 8:00 PM. Slot {tech} {slot_lbl} is held until 8:00 PM."
                    ),
                    "customer_message": None,
                    "payload": {"attempts": attempt},
                }
                c["next_route"] = "human_handoff"
            else:
                c["menu_outcome"] = "no_answer_retry"
                c["next_route"] = "calling_agent"
            events.append(
                new_event(
                    node=self.node_name,
                    step="menu_no_answer",
                    visit_id=c["visit_id"],
                    inputs={"attempt": attempt, "input": "no_answer"},
                    outputs={
                        "attempt": attempt,
                        "menu_outcome": c["menu_outcome"],
                        "next_route": c["next_route"],
                        "human_handoff": c["next_route"] == "human_handoff",
                    },
                    provider="simulated-telephony",
                    started=started,
                )
            )
            return c, events

        if itype == "dtmf":
            dtmf_key = str(inp.get("value", "")).strip()
            channel = "dtmf"
            add_turn(c, "customer", f"[keypad] {dtmf_key}", "dtmf")
            intent = {"1": "confirm", "2": "cancel", "3": "reschedule"}.get(dtmf_key, "wrong_key")
            analysis: CallResponseAnalysis | None = None
            step = "menu_dtmf"
        else:
            channel = "voice" if itype == "voice" else "text"
            customer_text = clean_text(inp.get("text") or inp.get("value") or "")
            add_turn(c, "customer", customer_text, channel)
            analysis, prompt_meta = self.chain.invoke(
                {"visit_summary": visit_summary, "channel": channel, "customer_text": customer_text}
            )
            intent = analysis.intent
            step = "menu_voice" if channel == "voice" else "menu_text"

        language = analysis.language if analysis is not None else "en"
        reply: str | None = None
        human_handoff = False

        if intent == "confirm":
            reply = messages.confirm_reply()
            add_turn(c, "agent", reply, "menu")
            add_response(c, phase="menu", outcome="confirm", channel=channel, dtmf_key=dtmf_key,
                         customer_text=customer_text, agent_reply=reply, language=language)
            c["menu_outcome"] = "confirm"
            c["next_route"] = "detail_agent"

        elif intent == "cancel":
            reply = messages.cancel_reply()
            add_turn(c, "agent", reply, "menu")
            add_response(c, phase="menu", outcome="cancel", channel=channel, dtmf_key=dtmf_key,
                         customer_text=customer_text, agent_reply=reply, language=language)
            c["menu_outcome"] = "cancel"
            c["outcome_status"] = "cancelled"
            c["outcome_call_outcome"] = "cancelled"
            c["outcome_priority"] = "normal"
            c["next_route"] = "finalize_visit"

        elif intent == "reschedule":
            reply = messages.reschedule_reply()
            add_turn(c, "agent", reply, "menu")
            add_response(c, phase="menu", outcome="reschedule", channel=channel, dtmf_key=dtmf_key,
                         customer_text=customer_text, agent_reply=reply, language=language)
            c["menu_outcome"] = "reschedule"
            c["next_route"] = "detail_agent"

        elif intent == "do_not_call":
            reply = messages.dnc_reply()
            add_turn(c, "agent", reply, "menu")
            add_response(c, phase="menu", outcome="do_not_call", channel=channel, dtmf_key=dtmf_key,
                         customer_text=customer_text, agent_reply=reply, language=language)
            c["menu_outcome"] = "do_not_call"
            c["outcome_status"] = "do_not_call"
            c["outcome_call_outcome"] = "do_not_call"
            c["outcome_priority"] = "normal"
            c["handoff"] = {
                "kind": "do_not_call_review",
                "priority": "normal",
                "reason": (
                    'Customer said "Do not call me again" — added to the do-not-call list, tomorrow\'s visit '
                    f"cancelled and slot {tech} {slot_lbl} released to the waiting list; compliance review queued."
                ),
                "customer_message": None,
                "payload": {"quote": customer_text or "", "stage": "menu"},
            }
            c["next_route"] = "finalize_visit"

        elif intent == "question":
            question = (analysis.question if analysis is not None and analysis.question else customer_text) or ""
            reply = messages.let_me_check()
            add_turn(c, "agent", reply, "menu")
            add_response(c, phase="menu", outcome="question", channel=channel, dtmf_key=dtmf_key,
                         customer_text=question, agent_reply=reply, language=language)
            c["menu_outcome"] = "question"
            c["pending_question"] = question
            c["rag_return_to"] = "calling_agent"
            c["call_resume_after_rag"] = True
            c["next_route"] = "rag_agent"

        else:
            c["invalid_attempts"] += 1
            given = f"pressed {dtmf_key}" if dtmf_key else f'said "{customer_text}"'
            if c["invalid_attempts"] >= MAX_INVALID_ATTEMPTS:
                reply = messages.callback_end_reply()
                add_turn(c, "agent", reply, "menu")
                add_response(c, phase="menu", outcome="wrong_key", channel=channel, dtmf_key=dtmf_key,
                             customer_text=customer_text, agent_reply=reply, language=language)
                c["menu_outcome"] = "wrong_key"
                c["outcome_status"] = "unconfirmed"
                c["outcome_call_outcome"] = "wrong_key"
                c["outcome_priority"] = "high"
                c["handoff"] = {
                    "kind": "unconfirmed_callback",
                    "priority": "high",
                    "reason": (
                        f"Invalid menu response on {MAX_INVALID_ATTEMPTS} attempts (customer {given} both times) — "
                        f"visit is unconfirmed; human to call back before 8:00 PM. Slot {tech} {slot_lbl} is held until 8:00 PM."
                    ),
                    "customer_message": None,
                    "payload": {"invalid_attempts": c["invalid_attempts"], "given": given},
                }
                c["next_route"] = "human_handoff"
                human_handoff = True
            else:
                reply = messages.invalid_key_reply()
                add_turn(c, "agent", reply, "menu")
                add_response(c, phase="menu", outcome="wrong_key", channel=channel, dtmf_key=dtmf_key,
                             customer_text=customer_text, agent_reply=reply, language=language)
                c["menu_outcome"] = "wrong_key_retry"
                c["next_route"] = "calling_agent"

        outputs: dict[str, Any] = {
            "attempt": attempt,
            "detected_intent": intent,
            "menu_outcome": c["menu_outcome"],
            "agent_reply": reply,
            "next_route": c["next_route"],
            "human_handoff": human_handoff,
        }
        inputs: dict[str, Any] = {"attempt": attempt, "channel": channel}
        if dtmf_key is not None:
            inputs["dtmf_key"] = dtmf_key
        if customer_text is not None:
            inputs["customer_text"] = customer_text

        events.append(
            new_event(
                node=self.node_name,
                step=step,
                visit_id=c["visit_id"],
                inputs=inputs,
                outputs=outputs,
                prompt=prompt_meta["prompt"] if prompt_meta else None,
                provider=prompt_meta["provider"] if prompt_meta else "dtmf-parser",
                started=started,
                status="fallback" if prompt_meta and prompt_meta.get("fallback_used") else "ok",
                error=prompt_meta.get("error") if prompt_meta else None,
            )
        )
        return c, events
