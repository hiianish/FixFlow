from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSONL_PATH = ROOT / "data" / "fine_tuning_samples.jsonl"

REQUIRED_KEYS = {
    "appliance", "problem", "problem_raw", "landmark", "preferred_time_raw", "preferred_slot",
    "slot_confidence", "vague_period", "urgent", "cancel_intent", "do_not_call", "language",
}
VALID_SLOTS = {"09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"}

def _load():
    return [json.loads(line) for line in JSONL_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]

def test_ten_valid_examples():
    rows = _load()
    assert len(rows) == 10
    for i, row in enumerate(rows, start=1):
        messages = row["messages"]
        assert [m["role"] for m in messages] == ["system", "user", "assistant"], f"line {i}"
        assert messages[0]["content"].strip() and messages[1]["content"].strip()
        target = json.loads(messages[2]["content"])
        assert REQUIRED_KEYS <= set(target), f"line {i}"
        assert target["slot_confidence"] in {"exact", "vague", "none"}
        if target["slot_confidence"] == "exact":
            assert target["preferred_slot"] in VALID_SLOTS
        else:
            assert target["preferred_slot"] is None
        assert target["language"] in {"en", "hi", "hinglish"}

def test_examples_cover_hindi_english_and_key_intents():
    rows = _load()
    langs = [json.loads(r["messages"][2]["content"])["language"] for r in rows]
    assert "hi" in langs and "en" in langs and "hinglish" in langs
    targets = [json.loads(r["messages"][2]["content"]) for r in rows]
    assert any(t["urgent"] for t in targets)
    assert any(t["do_not_call"] for t in targets)
    assert any(t["cancel_intent"] for t in targets)
    assert any(t["slot_confidence"] == "vague" for t in targets)
    assert any(t["slot_confidence"] == "exact" and t["preferred_slot"] for t in targets)
