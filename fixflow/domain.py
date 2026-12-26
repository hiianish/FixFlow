from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

SLOTS: list[str] = ["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]
SLOT_INDEX: dict[str, int] = {slot: i for i, slot in enumerate(SLOTS)}

SLOT_LABELS: dict[str, str] = {
    "09:00-11:00": "9:00–11:00 AM",
    "11:00-13:00": "11:00 AM–1:00 PM",
    "14:00-16:00": "2:00–4:00 PM",
    "16:00-18:00": "4:00–6:00 PM",
}

SLOT_LABELS_HI: dict[str, str] = {
    "09:00-11:00": "सुबह 9–11 बजे",
    "11:00-13:00": "11–1 बजे",
    "14:00-16:00": "दोपहर 2–4 बजे",
    "16:00-18:00": "शाम 4–6 बजे",
}

APPLIANCE_LABELS: dict[str, str] = {
    "refrigerator": "refrigerator",
    "washing_machine": "washing machine",
    "air_conditioner": "air conditioner",
    "microwave": "microwave",
    "water_heater": "water heater",
    "chimney": "chimney",
    "dishwasher": "dishwasher",
    "television": "television",
    "unknown": "appliance",
}

APPLIANCE_LABELS_HI: dict[str, str] = {
    "refrigerator": "फ्रिज",
    "washing_machine": "वॉशिंग मशीन",
    "air_conditioner": "एसी",
    "microwave": "माइक्रोवेव",
    "water_heater": "गीजर",
    "chimney": "चिमनी",
    "dishwasher": "डिशवॉशर",
    "television": "टीवी",
    "unknown": "उपकरण",
}

PROBLEM_LABELS_HI: dict[str, str] = {
    "not cooling": "ठंडा नहीं हो रहा",
    "not spinning": "स्पिन नहीं हो रहा",
    "not draining water": "पानी नहीं निकल रहा",
    "not heating": "गरम नहीं हो रहा",
    "leaking": "लीक हो रहा है",
    "making unusual noise": "अजीब आवाज़ आ रही है",
    "not working properly": "ठीक से काम नहीं कर रहा",
    "burning smell": "जलने की बू आ रही है",
}

LANGUAGE_LABELS: dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "hinglish": "Hindi (Roman script)",
    "unknown": "unknown language",
}

VISIT_STATUSES = (
    "scheduled",
    "confirmed",
    "rescheduled",
    "cancelled",
    "unconfirmed",
    "pending_human",
    "urgent_escalated",
    "do_not_call",
    "waitlist_scheduled",
)

SCHEDULE_STATUSES = (
    "scheduled",
    "confirmed",
    "rescheduled",
    "unconfirmed",
    "pending_human",
    "urgent",
    "waitlist_scheduled",
    "cancelled",
)

def tomorrow() -> date:
    return date.today() + timedelta(days=1)

def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def slot_label(slot: str | None) -> str:
    if not slot:
        return "—"
    return SLOT_LABELS.get(slot, slot)

def slot_label_hi(slot: str | None) -> str:
    if not slot:
        return "—"
    return SLOT_LABELS_HI.get(slot, slot)

def first_name(full_name: str | None) -> str:
    if not full_name:
        return ""
    return full_name.strip().split()[0]

def appliance_label(appliance: str | None) -> str:
    return APPLIANCE_LABELS.get(appliance or "unknown", appliance or "appliance")

def appliance_label_hi(appliance: str | None) -> str:
    return APPLIANCE_LABELS_HI.get(appliance or "unknown", appliance or "उपकरण")

def problem_label_hi(problem: str | None) -> str:
    if not problem:
        return "समस्या"
    return PROBLEM_LABELS_HI.get(problem, problem)
