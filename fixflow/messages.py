from __future__ import annotations

from .domain import appliance_label, appliance_label_hi, problem_label_hi, slot_label, slot_label_hi

def opening_line(name: str, visit_date: str, slot: str | None) -> str:
    return (
        f"Hello {name}, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair "
        f"visit booked for tomorrow ({visit_date}), between {slot_label(slot)}. "
        "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
    )

def menu_reprompt() -> str:
    return "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."

def invalid_key_reply() -> str:
    return (
        "Sorry, I didn't get that. Please press 1 to confirm tomorrow's visit, 2 to cancel, "
        "or 3 to reschedule."
    )

def callback_end_reply() -> str:
    return (
        "Sorry, I still didn't get a valid option. I'll have a colleague call you back to confirm "
        "your visit. Thank you."
    )

def confirm_reply() -> str:
    return "Thank you! Your visit for tomorrow is confirmed. I'll just take a few details for the technician."

def cancel_reply() -> str:
    return (
        "Your visit for tomorrow has been cancelled. There is no cancellation charge. "
        "Thank you for letting us know."
    )

def reschedule_reply() -> str:
    return "Sure, let's reschedule. I'll take a few details and find a new slot for you."

def dnc_reply() -> str:
    return (
        "I understand. I've added your number to our do-not-call list, so you won't get any more calls "
        "from FixFlow HomeCare. I've also cancelled tomorrow's visit. Sorry for the disturbance."
    )

def let_me_check() -> str:
    return "Let me check that for you."

def problem_question(lang: str = "en") -> str:
    if lang == "hi":
        return "कृपया बताइए, कौन सा उपकरण खराब हुआ है और क्या समस्या है?"
    return "What is the appliance problem you are facing?"

def landmark_question(lang: str = "en") -> str:
    if lang == "hi":
        return "घर के पास का कोई लैंडमार्क बता दीजिए?"
    return "What is a nearby landmark for your address?"

def slot_question(lang: str = "en") -> str:
    if lang == "hi":
        return (
            "कल के लिए आपको कौन सा समय ठीक रहेगा — सुबह 9–11, 11–1, दोपहर 2–4, या शाम 4–6?"
        )
    return (
        "Which time slot would you prefer tomorrow? We have 9:00–11:00 AM, 11:00 AM–1:00 PM, "
        "2:00–4:00 PM, or 4:00–6:00 PM."
    )

def clarify_options(period: str | None) -> str:
    if period == "morning":
        return "9:00–11:00 AM or 11:00 AM–1:00 PM"
    if period == "evening":
        return "4:00–6:00 PM"
    return "2:00–4:00 PM or 4:00–6:00 PM"

def clarify_question(period: str | None = None) -> str:
    return (
        f"We have {clarify_options(period)} open tomorrow. Which one should I book for you?"
        if period in {"morning", "evening"}
        else f"We have {clarify_options(period)} open after lunch tomorrow. Which one should I book for you?"
    )

def slot_full_offer(full_slot: str, alternatives: list[str]) -> str:
    if len(alternatives) == 1:
        offer = f"I can offer {slot_label(alternatives[0])} instead"
    else:
        labels = [slot_label(s) for s in alternatives]
        offer = "I can offer " + " or ".join(labels) + " instead"
    return (
        f"I'm sorry, {slot_label(full_slot)} tomorrow is fully booked. {offer} — would that work for you?"
    )

def slot_full_no_alternative(full_slot: str) -> str:
    return (
        f"I'm sorry, {slot_label(full_slot)} tomorrow is fully booked and I don't have another slot open. "
        "I'll put you on the waiting list and have a colleague call you back."
    )

def slot_offer_declined(full_slot: str) -> str:
    return (
        f"No problem. I'll put you on the waiting list for {slot_label(full_slot)} and have a colleague "
        "call you back to confirm. Your current slot is kept on hold until then."
    )

def cancel_reversal_reply() -> str:
    return (
        "I understand — if you won't be home tomorrow, I've cancelled your visit. There is no cancellation "
        "charge. If you'd like to book another day, just call us back. Thank you."
    )

def urgent_safety_reply() -> str:
    return (
        "Thank you for telling me — a burning smell can be dangerous. Please switch off and unplug the "
        "appliance if it is safe to do so, keep the windows open, and do not use it until a technician "
        "checks it."
    )

def urgent_handoff_reply() -> str:
    return (
        "I'm escalating this to a human colleague right now — they will call you back within 15 minutes. "
        "Please keep the appliance switched off until then."
    )

def unclear_handoff_reply() -> str:
    return (
        "No problem — I'll have a colleague call you back to confirm a time that works for you. "
        "Your original slot is kept on hold for now. Thank you."
    )

def incomplete_details_handoff_reply() -> str:
    return (
        "I'm sorry, I couldn't collect all the details. I'll have a colleague call you back to complete "
        "them. Your visit is kept on hold for now. Thank you."
    )

def final_summary(visit: dict, fields: dict, menu_outcome: str, language: str) -> str:
    customer_name = visit["customer"]["name"].split()[0]
    landmark = fields.get("landmark") or "—"
    slot = fields.get("preferred_slot") or ""
    problem = fields.get("problem") or "issue"
    appliance = fields.get("appliance") or "unknown"
    rescheduled = menu_outcome == "reschedule"

    if language == "hi":
        slot_hi = slot_label_hi(slot)
        body = (
            f"{appliance_label_hi(appliance)} की समस्या: {problem_label_hi(problem)}, लैंडमार्क: {landmark}, "
            f"और समय: {slot_hi}"
        )
        if rescheduled and fields.get("alternate_accepted") and fields.get("requested_slot_full"):
            first = (
                f"धन्यवाद, {customer_name}! {slot_label_hi(fields['requested_slot_full'])} का स्लॉट फुल था, "
                f"इसलिए मैंने आपकी विज़िट {slot_hi} पर शिफ्ट कर दी है — {body}।"
            )
        elif rescheduled:
            first = f"धन्यवाद, {customer_name}! मैंने आपकी विज़िट {slot_hi} पर री-शेड्यूल कर दी है — {body}।"
        else:
            first = f"धन्यवाद, {customer_name}! मैंने नोट किया — {body}।"
        return first + f" तकनीशियन कल {slot_hi} के बीच पहुँचेगा। आपको SMS पर पुष्टि मिल जाएगी।"

    body = (
        f"I've noted your {appliance_label(appliance)} problem ({problem}), landmark \"{landmark}\", "
        f"and preferred slot {slot_label(slot)} tomorrow"
    )
    if rescheduled and fields.get("alternate_accepted") and fields.get("requested_slot_full"):
        return (
            f"Thank you, {customer_name}. {slot_label(fields['requested_slot_full'])} was fully booked, "
            f"so I've moved your visit to {slot_label(slot)} tomorrow for the {appliance_label(appliance)} "
            f"problem ({problem}); landmark \"{landmark}\". You'll get an SMS confirmation shortly."
        )
    if rescheduled:
        return (
            f"Thank you, {customer_name}. I've rescheduled your visit to {slot_label(slot)} tomorrow for the "
            f"{appliance_label(appliance)} problem ({problem}); landmark \"{landmark}\". "
            "You'll get an SMS confirmation shortly."
        )
    return f"Thank you, {customer_name}. {body}. Our technician will visit you in that slot — you'll get an SMS confirmation shortly."
