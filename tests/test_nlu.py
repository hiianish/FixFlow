from __future__ import annotations

import json
from pathlib import Path

import pytest

from fixflow.nlu import (
    analyze_detail_message,
    classify_call_voice,
    detect_language,
    parse_slot,
)

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = {
    s["case"]: s
    for s in json.loads((ROOT / "data" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
}

@pytest.mark.parametrize(
    ("text", "slot"),
    [
        ("Tomorrow 9 to 11 in the morning.", "09:00-11:00"),
        ("subah 9 se 11", "09:00-11:00"),
        ("सुबह 9 से 11", "09:00-11:00"),
        ("9am to 11am works", "09:00-11:00"),
        ("9:00-11:00", "09:00-11:00"),
        ("11 to 1", "11:00-13:00"),
        ("11 AM - 1 PM", "11:00-13:00"),
        ("Okay, 2 to 4 PM works for me.", "14:00-16:00"),
        ("2pm-4pm", "14:00-16:00"),
        ("dopahar 2 baje", "14:00-16:00"),
        ("14:00 to 16:00", "14:00-16:00"),
        ("4 to 6", "16:00-18:00"),
        ("shaam 5 baje", "16:00-18:00"),
        ("4pm to 6pm", "16:00-18:00"),
    ],
)
def test_parse_slot_exact(text: str, slot: str) -> None:
    info = parse_slot(text)
    assert info["confidence"] == "exact"
    assert info["slot"] == slot

@pytest.mark.parametrize(
    ("text", "period"),
    [
        ("Come sometime after lunch, maybe.", "afternoon"),
        ("I'm not sure, maybe either one.", None),
        ("tomorrow morning", "morning"),
        ("shaam ko aa jana", "evening"),
        ("dopahar ke baad", "afternoon"),
    ],
)
def test_parse_slot_vague(text: str, period: str | None) -> None:
    info = parse_slot(text)
    assert info["confidence"] == "vague"
    assert info["slot"] is None
    assert info["vague_period"] == period

def test_parse_slot_none_for_plain_problem_statement() -> None:
    info = parse_slot("The washing machine is not draining water.")
    assert info["confidence"] == "none"
    assert info["slot"] is None

def test_detect_language() -> None:
    assert detect_language("फ्रिज ठीक नहीं चल रहा है") == "hi"
    assert detect_language("Mera fridge theek nahi chal raha hai") == "hinglish"
    assert detect_language("My fridge is not cooling") == "en"

def test_case_3_cancel_reversal_is_detected() -> None:
    analysis = analyze_detail_message(SCENARIOS[3]["detail_inputs"][0], "problem")
    assert analysis.cancel_intent is True
    assert analysis.question is None

def test_case_4_vague_after_lunch_flow() -> None:
    messages = SCENARIOS[4]["detail_inputs"]
    a1 = analyze_detail_message(messages[0], "problem")
    assert (a1.appliance, a1.problem) == ("washing_machine", "not draining water")
    a2 = analyze_detail_message(messages[1], "landmark")
    assert a2.landmark == "Near the bus depot in Andheri East"
    a3 = analyze_detail_message(messages[2], "slot")
    assert a3.slot_confidence == "vague" and a3.preferred_slot is None and a3.vague_period == "afternoon"
    a4 = analyze_detail_message(messages[3], "clarify")
    assert a4.slot_confidence == "vague" and a4.preferred_slot is None

def test_case_5_problem_landmark_full_slot_and_offer_acceptance() -> None:
    messages = SCENARIOS[5]["detail_inputs"]
    a1 = analyze_detail_message(messages[0], "problem")
    assert (a1.appliance, a1.problem) == ("air_conditioner", "not cooling")
    a2 = analyze_detail_message(messages[1], "landmark")
    assert a2.landmark == "Opposite the bus depot in Sector 12, Kharghar"
    a3 = analyze_detail_message(messages[2], "slot")
    assert a3.preferred_slot == "09:00-11:00" and a3.slot_confidence == "exact"
    a4 = analyze_detail_message(messages[3], "slot_offer")
    assert a4.preferred_slot == "14:00-16:00"
    assert a4.offer_response == "accept"

def test_case_6_burning_smell_is_urgent() -> None:
    analysis = analyze_detail_message(SCENARIOS[6]["detail_inputs"][0], "problem")
    assert analysis.urgent is True
    assert analysis.problem == "burning smell"
    assert analysis.appliance == "microwave"

def test_case_7_cost_question_is_not_treated_as_details() -> None:
    analysis = analyze_detail_message(SCENARIOS[7]["detail_inputs"][0], "problem")
    assert analysis.question == "How much will the repair cost?"
    assert analysis.problem is None
    assert analysis.urgent is False
    assert analysis.cancel_intent is False

def test_case_8_voice_do_not_call() -> None:
    analysis = classify_call_voice(SCENARIOS[8]["call_inputs"][0]["text"])
    assert analysis.intent == "do_not_call"

def test_case_9_hindi_all_in_one_message() -> None:
    analysis = analyze_detail_message(SCENARIOS[9]["detail_inputs"][0], "problem")
    assert analysis.language == "hi"
    assert analysis.appliance == "refrigerator"
    assert analysis.problem == "not working properly"
    assert analysis.problem_raw == "फ्रिज ठीक नहीं चल रहा है"
    assert analysis.landmark == "अंधेरी ईस्ट स्टेशन के पास"
    assert analysis.preferred_slot == "09:00-11:00"
    assert analysis.slot_confidence == "exact"
    assert analysis.question is None

def test_case_10_english_all_in_one_message() -> None:
    analysis = analyze_detail_message(SCENARIOS[10]["detail_inputs"][0], "problem")
    assert analysis.language == "en"
    assert analysis.appliance == "washing_machine"
    assert analysis.problem == "not spinning"
    assert analysis.landmark == "Near the bus depot in Andheri West"
    assert analysis.preferred_slot == "09:00-11:00"
    assert analysis.question is None

@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Yes, please confirm.", "confirm"),
        ("Haan theek hai", "confirm"),
        ("Please cancel the visit", "cancel"),
        ("Can I reschedule to tomorrow evening?", "reschedule"),
        ("Do not call me again.", "do_not_call"),
        ("What are your charges?", "question"),
        ("blah blah", "unknown"),
    ],
)
def test_classify_call_voice(text: str, intent: str) -> None:
    assert classify_call_voice(text).intent == intent

def test_hinglish_landmark_drops_filler_words() -> None:
    analysis = analyze_detail_message("Main Andheri East station ke paas rehta hoon", "landmark")
    assert analysis.landmark == "Andheri East station ke paas"
