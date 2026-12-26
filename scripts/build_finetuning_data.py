from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SYSTEM = (
    "You are FixFlow HomeCare's detail-extraction model for appliance repair confirmation calls. "
    "Convert the customer's reply (Hindi, Hinglish or English) into one JSON object with keys: "
    "appliance, problem, problem_raw, landmark, preferred_time_raw, preferred_slot, slot_confidence, "
    "vague_period, urgent, cancel_intent, do_not_call, language. "
    "Valid slots: 09:00-11:00 (9-11 AM), 11:00-13:00 (11 AM-1 PM), 14:00-16:00 (2-4 PM), 16:00-18:00 (4-6 PM). "
    "preferred_slot is null unless the customer clearly chose one valid slot (slot_confidence='exact'); "
    "vague phrases like 'after lunch, maybe' get slot_confidence='vague' and preferred_slot=null. "
    "Use null for unknown fields. language is one of en, hi, hinglish. Return JSON only."
)

def target(**overrides):
    base = {
        "appliance": None,
        "problem": None,
        "problem_raw": None,
        "landmark": None,
        "preferred_time_raw": None,
        "preferred_slot": None,
        "slot_confidence": "none",
        "vague_period": None,
        "urgent": False,
        "cancel_intent": False,
        "do_not_call": False,
        "language": "en",
    }
    base.update(overrides)
    return base

EXAMPLES: list[tuple[str, dict]] = [
    (
        "फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11",
        target(
            appliance="refrigerator",
            problem="not working properly",
            problem_raw="फ्रिज ठीक नहीं चल रहा है",
            landmark="अंधेरी ईस्ट स्टेशन के पास",
            preferred_time_raw="फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11",
            preferred_slot="09:00-11:00",
            slot_confidence="exact",
            language="hi",
        ),
    ),
    (
        "My washing machine is not spinning properly, I live near the bus depot in Andheri West, and 9 to 11 tomorrow morning is fine.",
        target(
            appliance="washing_machine",
            problem="not spinning",
            problem_raw="My washing machine is not spinning properly",
            landmark="Near the bus depot in Andheri West",
            preferred_time_raw="My washing machine is not spinning properly, I live near the bus depot in Andheri West, and 9 to 11 tomorrow morning is fine.",
            preferred_slot="09:00-11:00",
            slot_confidence="exact",
            language="en",
        ),
    ),
    (
        "Mera washing machine pani drain nahi kar raha, kal subah 9 se 11 theek hai",
        target(
            appliance="washing_machine",
            problem="not draining water",
            problem_raw="Mera washing machine pani drain nahi kar raha",
            preferred_time_raw="Mera washing machine pani drain nahi kar raha, kal subah 9 se 11 theek hai",
            preferred_slot="09:00-11:00",
            slot_confidence="exact",
            language="hinglish",
        ),
    ),
    (
        "The AC is not cooling properly.",
        target(
            appliance="air_conditioner",
            problem="not cooling",
            problem_raw="The AC is not cooling properly",
            language="en",
        ),
    ),
    (
        "I'm near the temple in Green Park.",
        target(landmark="Near the temple in Green Park", language="en"),
    ),
    (
        "Andheri East station ke paas rehta hoon, shaam ko 5 baje ke aas paas aa jana",
        target(
            landmark="Andheri East station ke paas",
            preferred_time_raw="shaam ko 5 baje ke aas paas aa jana",
            preferred_slot="16:00-18:00",
            slot_confidence="exact",
            language="hinglish",
        ),
    ),
    (
        "Come sometime after lunch, maybe.",
        target(
            preferred_time_raw="Come sometime after lunch, maybe.",
            slot_confidence="vague",
            vague_period="afternoon",
            language="en",
        ),
    ),
    (
        "There is a burning smell coming from the microwave.",
        target(
            appliance="microwave",
            problem="burning smell",
            problem_raw="There is a burning smell coming from the microwave",
            urgent=True,
            language="en",
        ),
    ),
    (
        "Do not call me again.",
        target(do_not_call=True, language="en"),
    ),
    (
        "Actually, I will not be home.",
        target(cancel_intent=True, language="en"),
    ),
]

def main() -> None:
    out = ROOT / "data" / "fine_tuning_samples.jsonl"
    lines = []
    for user_text, assistant in EXAMPLES:
        record = {
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": json.dumps(assistant, ensure_ascii=False)},
            ]
        }
        lines.append(json.dumps(record, ensure_ascii=False))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(lines)} examples to {out}")

if __name__ == "__main__":
    main()
