from __future__ import annotations

import json
import time
from copy import deepcopy
from datetime import date
from typing import Any

from .. import messages
from ..context import AppContext
from ..domain import slot_label
from ..llm import StructuredChain, build_chat_model
from ..nlu import analyze_detail_message, clean_text
from ..schemas import DetailTurnAnalysis
from ..tracing import new_event
from .common import add_response, add_turn, next_detail_input
from .prompts import DETAIL_PROMPT

MAX_DETAIL_TURNS = 8

def empty_detail_fields() -> dict[str, Any]:
    return {
        "appliance": None,
        "problem": None,
        "problem_raw": None,
        "landmark": None,
        "preferred_slot": None,
        "preferred_time_raw": None,
        "slot_confidence": "none",
        "vague_period": None,
        "clarify_attempted": False,
        "needs_clarification": False,
        "alternate_accepted": False,
        "requested_slot_full": None,
        "vague_quote": None,
        "offered_slots": [],
    }

class DetailAgent:
    node_name = "detail_agent"

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.settings = ctx.settings
        self.chain = StructuredChain(
            name="detail_agent.extract",
            prompt=DETAIL_PROMPT,
            schema=DetailTurnAnalysis,
            mock_fn=lambda v: analyze_detail_message(v["customer_text"], v["expected_field"]),
            settings=ctx.settings,
            model=build_chat_model(ctx.settings),
        )

    def run(self, current: dict[str, Any], interactive: bool) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        c = deepcopy(current)
        events: list[dict[str, Any]] = []
        fields = c["detail_fields"]
        visit = c["visit"]
        customer = visit["customer"]
        lang_pref = customer.get("preferred_language", "en")
        visit_date = date.fromisoformat(visit["visit_date"])
        visit_id = c["visit_id"]
        schedule = visit.get("schedule") or {}
        tech = schedule.get("technician_id") or "—"
        base_slot = schedule.get("slot") or visit["initial_slot"]
        base_slot_lbl = slot_label(base_slot)

        if not c["detail_started"]:
            c["detail_started"] = True
            add_turn(c, "agent", messages.problem_question(lang_pref))
            c["last_question_field"] = "problem"
        elif c.pop("detail_resume_after_rag", False):
            if self._maybe_finalize(c, events):
                return c, events

        for _ in range(MAX_DETAIL_TURNS):
            inp_raw = next_detail_input(c, interactive)
            if inp_raw is None:

                reply = messages.incomplete_details_handoff_reply()
                add_turn(c, "system", "(Scripted conversation ended before all details were collected.)", "handoff")
                fields["needs_clarification"] = True
                c["handoff"] = {
                    "kind": "unclear_details",
                    "priority": "normal",
                    "reason": (
                        f"Call ended before all details were collected (missing: "
                        f"{', '.join(self._missing(fields)) or 'none'}) — human to call back and complete them; "
                        f"original slot {tech} {base_slot_lbl} is held."
                    ),
                    "customer_message": reply,
                    "payload": {"missing": self._missing(fields)},
                }
                self._finish(c, "pending_human", "incomplete_details", "normal", "human_handoff")
                return c, events

            inp = clean_text(str(inp_raw))
            if not inp:
                continue
            add_turn(c, "customer", inp, "text")
            expected = c.get("last_question_field") or "problem"
            known = {k: fields.get(k) for k in ("appliance", "problem", "problem_raw", "landmark", "preferred_slot", "slot_confidence")}
            t0 = time.perf_counter()
            analysis, meta = self.chain.invoke(
                {"customer_text": inp, "expected_field": expected, "known_json": json.dumps(known, ensure_ascii=False)}
            )
            events.append(
                new_event(
                    node=self.node_name,
                    step="extract_turn",
                    visit_id=visit_id,
                    inputs={"expected_field": expected, "customer_text": inp},
                    outputs=analysis.model_dump(exclude_none=True),
                    prompt=meta["prompt"],
                    provider=meta["provider"],
                    started=t0,
                    status="fallback" if meta.get("fallback_used") else "ok",
                    error=meta.get("error"),
                )
            )
            c["detail_turns"].append(
                {"turn": len(c["detail_turns"]) + 1, "expected_field": expected, "customer_text": inp,
                 "analysis": analysis.model_dump(exclude_none=True)}
            )
            if analysis.language in ("en", "hi", "hinglish"):
                if c["detail_language"] is None or analysis.language == "hi":
                    c["detail_language"] = analysis.language
            lang_out = c["detail_language"] or "en"

            if analysis.do_not_call:
                reply = messages.dnc_reply()
                add_turn(c, "agent", reply)
                add_response(c, phase="detail", outcome="do_not_call", customer_text=inp, agent_reply=reply, language=analysis.language)
                c["handoff"] = {
                    "kind": "do_not_call_review",
                    "priority": "normal",
                    "reason": (
                        'Customer said "Do not call me again" after confirming — added to the do-not-call list, '
                        f"tomorrow's visit cancelled and slot {tech} {base_slot_lbl} released to the waiting list; "
                        "compliance review queued."
                    ),
                    "customer_message": None,
                    "payload": {"quote": inp, "stage": "detail"},
                }
                self._finish(c, "do_not_call", "do_not_call", "normal", "finalize_visit")
                return c, events

            if analysis.cancel_intent:
                reply = messages.cancel_reversal_reply()
                add_turn(c, "agent", reply)
                add_response(c, phase="detail", outcome="cancel_reversal", customer_text=inp, agent_reply=reply, language=analysis.language)
                self._finish(c, "cancelled", "cancelled_after_confirm", "normal", "finalize_visit")
                return c, events

            if analysis.urgent:
                self._merge(fields, analysis)
                reply = messages.urgent_safety_reply()
                add_turn(c, "agent", reply)
                add_response(c, phase="detail", outcome="urgent_report", customer_text=inp, agent_reply=reply, language=analysis.language)
                problem_txt = (fields.get("problem") or "safety hazard").capitalize()
                c["handoff"] = {
                    "kind": "urgent_safety",
                    "priority": "urgent",
                    "reason": (
                        f"{problem_txt} reported — possible fire or electric-shock hazard; safety instructions given "
                        f"and the case was escalated to a human immediately; technician flagged URGENT for {base_slot_lbl}."
                    ),
                    "customer_message": messages.urgent_handoff_reply(),
                    "payload": {"quote": inp, "appliance": fields.get("appliance")},
                }
                self._finish(c, "urgent_escalated", "urgent", "urgent", "human_handoff")
                return c, events

            if analysis.question:
                self._merge(fields, analysis)
                reply = messages.let_me_check()
                add_turn(c, "agent", reply, "question")
                add_response(c, phase="detail", outcome="question", customer_text=analysis.question or inp, agent_reply=reply, language=analysis.language)
                c["pending_question"] = analysis.question or inp
                c["rag_return_to"] = "detail_agent"
                c["detail_resume_after_rag"] = True
                c["next_route"] = "rag_agent"
                return c, events

            if expected == "slot_offer":
                result = self._handle_slot_offer(c, fields, analysis, inp, visit_date, tech, base_slot_lbl, lang_out)
                if result == "continue":
                    continue
                return c, events

            self._merge(fields, analysis)
            if fields["slot_confidence"] == "vague" and not fields.get("vague_quote") and analysis.preferred_time_raw:
                fields["vague_quote"] = analysis.preferred_time_raw

            have_problem = bool(fields.get("problem"))
            have_landmark = bool(fields.get("landmark"))

            if have_problem and have_landmark:

                if fields["slot_confidence"] == "exact" and fields.get("preferred_slot"):
                    requested = fields["preferred_slot"]
                    if self.ctx.store.slot_has_room(visit_id, visit_date, requested):
                        reply = messages.final_summary(visit, fields, c["menu_outcome"], lang_out)
                        add_turn(c, "agent", reply)
                        add_response(c, phase="detail", outcome="details_provided", customer_text=inp, agent_reply=reply, language=analysis.language)
                        if c["menu_outcome"] == "reschedule":
                            self._finish(c, "rescheduled", "rescheduled", "normal", "finalize_visit")
                        else:
                            self._finish(c, "confirmed", "confirmed", "normal", "finalize_visit")
                        return c, events

                    fields["requested_slot_full"] = requested
                    alternatives = self._alternative_slots(c, visit_date, exclude={requested})
                    if alternatives:
                        fields["offered_slots"] = alternatives
                        reply = messages.slot_full_offer(requested, alternatives)
                        add_turn(c, "agent", reply)
                        add_response(c, phase="detail", outcome="slot_full_offer", customer_text=inp, agent_reply=reply, language=analysis.language)
                        c["last_question_field"] = "slot_offer"
                        continue

                    reply = messages.slot_full_no_alternative(requested)
                    add_turn(c, "agent", reply)
                    add_response(c, phase="detail", outcome="slot_full_no_alternative", customer_text=inp, agent_reply=reply, language=analysis.language)
                    c["handoff"] = {
                        "kind": "slot_unavailable",
                        "priority": "normal",
                        "reason": (
                            f"Requested slot {slot_label(requested)} is fully booked and no other slot is open — "
                            f"customer to be offered a wait-list place; current slot {tech} {base_slot_lbl} kept on hold."
                        ),
                        "customer_message": None,
                        "payload": {"requested_slot": requested, "quote": inp},
                    }
                    self._finish(c, "pending_human", "slot_unavailable", "normal", "finalize_visit")
                    return c, events

                if fields["slot_confidence"] == "vague":
                    if not fields.get("clarify_attempted"):
                        fields["clarify_attempted"] = True
                        reply = messages.clarify_question(fields.get("vague_period"))
                        add_turn(c, "agent", reply)
                        add_response(c, phase="detail", outcome="slot_vague_clarify", customer_text=inp, agent_reply=reply, language=analysis.language)
                        c["last_question_field"] = "clarify"
                        continue

                    first_quote = fields.get("vague_quote") or fields.get("preferred_time_raw") or inp
                    options_txt = messages.clarify_options(fields.get("vague_period"))
                    reply = messages.unclear_handoff_reply()
                    fields["needs_clarification"] = True
                    add_response(c, phase="detail", outcome="clarification_unclear", customer_text=inp, agent_reply=reply, language=analysis.language)
                    c["handoff"] = {
                        "kind": "unclear_details",
                        "priority": "normal",
                        "reason": (
                            f'Preferred time "{first_quote}" is still unclear after one clarification '
                            f'(customer said "{inp}") — human to confirm {options_txt}; original slot '
                            f"{tech} {base_slot_lbl} is held."
                        ),
                        "customer_message": reply,
                        "payload": {"preferred_time_raw": first_quote, "clarification_reply": inp},
                    }
                    self._finish(c, "pending_human", "unclear_details", "normal", "human_handoff")
                    return c, events

                reply = messages.slot_question(lang_pref)
                add_turn(c, "agent", reply)
                add_response(c, phase="detail", outcome="details_incomplete", customer_text=inp, agent_reply=reply, language=analysis.language)
                c["last_question_field"] = "slot"
                continue

            if not have_problem:
                reply = messages.problem_question(lang_pref)
                c["last_question_field"] = "problem"
            else:
                reply = messages.landmark_question(lang_pref)
                c["last_question_field"] = "landmark"
            add_turn(c, "agent", reply)
            add_response(c, phase="detail", outcome="details_incomplete", customer_text=inp, agent_reply=reply, language=analysis.language)
            continue

        reply = messages.incomplete_details_handoff_reply()
        c["handoff"] = {
            "kind": "unclear_details",
            "priority": "normal",
            "reason": (
                f"Details conversation did not converge within {MAX_DETAIL_TURNS} turns — human to call back; "
                f"original slot {tech} {base_slot_lbl} is held."
            ),
            "customer_message": reply,
            "payload": {"fields": fields},
        }
        self._finish(c, "pending_human", "incomplete_details", "normal", "human_handoff")
        return c, events

    @staticmethod
    def _finish(c: dict[str, Any], status: str, call_outcome: str, priority: str, route: str) -> None:
        c["outcome_status"] = status
        c["outcome_call_outcome"] = call_outcome
        c["outcome_priority"] = priority
        c["next_route"] = route

    @staticmethod
    def _missing(fields: dict[str, Any]) -> list[str]:
        missing = []
        if not fields.get("problem"):
            missing.append("problem")
        if not fields.get("landmark"):
            missing.append("landmark")
        if fields.get("slot_confidence") != "exact":
            missing.append("preferred_slot")
        return missing

    @staticmethod
    def _merge(fields: dict[str, Any], analysis: DetailTurnAnalysis) -> None:
        if analysis.appliance and not fields.get("appliance"):
            fields["appliance"] = analysis.appliance
        if analysis.problem:
            fields["problem"] = analysis.problem
            fields["problem_raw"] = analysis.problem_raw or fields.get("problem_raw")
            if not fields.get("appliance"):
                fields["appliance"] = analysis.appliance or "unknown"
        if analysis.landmark and not fields.get("landmark"):
            fields["landmark"] = analysis.landmark
        if analysis.slot_confidence == "exact" and analysis.preferred_slot:
            fields["preferred_slot"] = analysis.preferred_slot
            fields["slot_confidence"] = "exact"
            fields["preferred_time_raw"] = analysis.preferred_time_raw or fields.get("preferred_time_raw")
            fields["vague_period"] = None
        elif analysis.slot_confidence == "vague" and fields.get("slot_confidence") != "exact":
            fields["slot_confidence"] = "vague"
            if not fields.get("preferred_time_raw"):
                fields["preferred_time_raw"] = analysis.preferred_time_raw
            fields["vague_period"] = fields.get("vague_period") or analysis.vague_period

    def _alternative_slots(self, c: dict[str, Any], visit_date: date, exclude: set[str]) -> list[str]:
        schedule = c["visit"].get("schedule") or {}
        excluded = set(exclude)
        if schedule.get("slot"):
            excluded.add(schedule["slot"])
        result: list[str] = []
        for row in self.ctx.store.open_slots(visit_date):
            if row["slot"] in excluded or row["slot"] in result:
                continue
            result.append(row["slot"])
        return result

    def _handle_slot_offer(
        self,
        c: dict[str, Any],
        fields: dict[str, Any],
        analysis: DetailTurnAnalysis,
        inp: str,
        visit_date: date,
        tech: str,
        base_slot_lbl: str,
        lang_out: str,
    ) -> str:
        visit = c["visit"]
        offers = list(fields.get("offered_slots") or [])
        full_slot = fields.get("requested_slot_full")

        rule = analyze_detail_message(inp, "slot_offer")
        offer_response = analysis.offer_response
        named = analysis.preferred_slot
        if offer_response is None:
            offer_response = rule.offer_response
            if named is None:
                named = rule.preferred_slot
        if offer_response != "accept" and named is not None and named in offers:
            offer_response = "accept"
        if offer_response == "accept":
            if named is None:
                chosen = offers[0] if offers else None
            else:
                chosen = named
                if chosen not in offers and not self.ctx.store.slot_has_room(c["visit_id"], visit_date, chosen):
                    reply = messages.slot_full_offer(named, offers)
                    add_turn(c, "agent", reply)
                    add_response(c, phase="detail", outcome="slot_offer_retry", customer_text=inp, agent_reply=reply, language=analysis.language)
                    c["last_question_field"] = "slot_offer"
                    return "continue"
            if chosen is None:
                pass
            else:
                fields["preferred_slot"] = chosen
                fields["slot_confidence"] = "exact"
                fields["alternate_accepted"] = True
                fields["preferred_time_raw"] = analysis.preferred_time_raw or inp
                fields["vague_period"] = None
                reply = messages.final_summary(visit, fields, c["menu_outcome"], lang_out)
                add_turn(c, "agent", reply)
                add_response(c, phase="detail", outcome="slot_offer_accepted", customer_text=inp, agent_reply=reply, language=analysis.language)
                self._finish(c, "rescheduled", "rescheduled", "normal", "finalize_visit")
                return "done"

        reply = messages.slot_offer_declined(full_slot) if full_slot else messages.incomplete_details_handoff_reply()
        add_turn(c, "agent", reply)
        add_response(
            c,
            phase="detail",
            outcome="slot_offer_declined" if offer_response == "decline" else "slot_offer_unclear",
            customer_text=inp,
            agent_reply=reply,
            language=analysis.language,
        )
        full_lbl = slot_label(full_slot) if full_slot else "the requested slot"
        c["handoff"] = {
            "kind": "slot_unavailable",
            "priority": "normal",
            "reason": (
                f'Requested slot {full_lbl} is full and no alternative was accepted (customer: "{inp}") — '
                f"human to confirm a wait-list place or another day; current slot {tech} {base_slot_lbl} is held."
            ),
            "customer_message": None,
            "payload": {"quote": inp, "requested_slot": full_slot, "offered": offers},
        }
        self._finish(c, "pending_human", "slot_unavailable", "normal", "finalize_visit")
        return "done"

    def _maybe_finalize(self, c: dict[str, Any], events: list[dict[str, Any]]) -> bool:
        fields = c["detail_fields"]
        visit = c["visit"]
        customer = visit["customer"]
        lang_pref = customer.get("preferred_language", "en")
        visit_date = date.fromisoformat(visit["visit_date"])
        schedule = visit.get("schedule") or {}
        tech = schedule.get("technician_id") or "—"
        base_slot_lbl = slot_label(schedule.get("slot") or visit["initial_slot"])
        lang_out = c.get("detail_language") or "en"

        if fields.get("problem") and fields.get("landmark") and fields.get("preferred_slot") and fields.get("slot_confidence") == "exact":
            requested = fields["preferred_slot"]
            if self.ctx.store.slot_has_room(c["visit_id"], visit_date, requested):
                reply = messages.final_summary(visit, fields, c["menu_outcome"], lang_out)
                add_turn(c, "agent", reply)
                add_response(c, phase="detail", outcome="details_provided", customer_text="(details already collected)", agent_reply=reply, language=lang_out)
                if c["menu_outcome"] == "reschedule":
                    self._finish(c, "rescheduled", "rescheduled", "normal", "finalize_visit")
                else:
                    self._finish(c, "confirmed", "confirmed", "normal", "finalize_visit")
                return True

        if not fields.get("problem"):
            msg = messages.problem_question(lang_pref)
            c["last_question_field"] = "problem"
        elif not fields.get("landmark"):
            msg = messages.landmark_question(lang_pref)
            c["last_question_field"] = "landmark"
        elif fields.get("slot_confidence") == "vague" and not fields.get("clarify_attempted"):
            fields["clarify_attempted"] = True
            msg = messages.clarify_question(fields.get("vague_period"))
            c["last_question_field"] = "clarify"
        else:
            msg = messages.slot_question(lang_pref)
            c["last_question_field"] = "slot"
        add_turn(c, "agent", msg)
        return False
