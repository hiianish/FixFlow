from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

def add_turn(c: dict[str, Any], speaker: str, text: str, kind: str = "message") -> None:
    c["transcript"].append(
        {
            "speaker": speaker,
            "text": text,
            "kind": kind,
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )

def add_response(
    c: dict[str, Any],
    *,
    phase: str,
    outcome: str,
    channel: str = "text",
    dtmf_key: str | None = None,
    customer_text: str | None = None,
    agent_reply: str | None = None,
    language: str | None = None,
) -> None:
    c["call_responses"].append(
        {
            "visit_id": c["visit_id"],
            "customer_id": c["customer_id"],
            "attempt_no": max(1, int(c.get("call_attempt", 1))),
            "phase": phase,
            "channel": channel,
            "dtmf_key": dtmf_key,
            "outcome": outcome,
            "customer_text": customer_text,
            "agent_reply": agent_reply,
            "language": language,
        }
    )

def next_call_input(c: dict[str, Any], interactive: bool) -> dict[str, Any] | None:
    if interactive:
        return prompt_call_input(c)
    if c["call_inputs"]:
        return c["call_inputs"].pop(0)
    return None

def prompt_call_input(c: dict[str, Any]) -> dict[str, Any]:
    name = c["visit"]["customer"]["name"]
    print("\n--- LIVE CALL: %s (%s) | %s ---" % (name, c["visit_id"], c["visit"]["visit_date"]))
    while True:
        try:
            raw = input(
                "Customer reply → type 1/2/3/other key, 'no_answer', or a spoken sentence: "
            ).strip()
        except EOFError:
            raw = "no_answer"
        low = raw.lower()
        if low in {"no_answer", "no answer", "na", "none", ""}:
            return {"type": "no_answer"}
        if raw in {"1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "*", "#"}:
            return {"type": "dtmf", "value": raw}
        return {"type": "voice", "text": raw}

def next_detail_input(c: dict[str, Any], interactive: bool) -> str | None:
    if interactive:
        try:
            return input("Customer says: ").strip()
        except EOFError:
            return None
    if c["detail_inputs"]:
        return str(c["detail_inputs"].pop(0))
    return None
