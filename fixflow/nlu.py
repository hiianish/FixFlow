from __future__ import annotations

import re
from typing import Any

from .schemas import CallResponseAnalysis, DetailTurnAnalysis

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_HINGLISH_TOKENS = {
    "hai", "nahi", "nahin", "karo", "kar", "karna", "kripya", "subah", "shaam", "sham",
    "theek", "thik", "chal", "raha", "rahi", "rahe", "ghar", "ke", "ki", "ka", "se", "ko",
    "mein", "me", "mat", "aana", "aao", "paas", "pas", "baje", "dopahar", "kal", "aaj",
    "mera", "meri", "mujhe", "nahin", "aur", "bhi", "ho", "hoon", "hu", "karva", "dijiye",
}

def clean_text(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())

def detect_language(text: str | None) -> str:
    text = text or ""
    if _DEVANAGARI_RE.search(text):
        return "hi"
    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if len(tokens & _HINGLISH_TOKENS) >= 2:
        return "hinglish"
    return "en"

def _any(text_low: str, patterns: list[str] | tuple[str, ...]) -> bool:
    return any(re.search(p, text_low) for p in patterns)

_DNC_PATTERNS = (
    r"do not call", r"don'?t call", r"never call", r"stop calling", r"no more calls?",
    r"remove my number", r"mat call", r"call mat", r"phone mat", r"fir se call", r"dobara call",
    r"mujhe call mat", r"call na kare?", r"calling band", r"दोबारा (?:कॉल|फोन) (?:न )?कर",
    r"कॉल (?:न )?कर", r"फोन (?:न )?कर", r"फ़ोन (?:न )?कर",
)

_CANCEL_PATTERNS = (
    r"not be home", r"won'?t be home", r"will not be (?:at )?home", r"not at home",
    r"won'?t be there", r"can'?t be home", r"cannot be home", r"cancel (?:it|the visit|my visit|kar ?do|karo|kar dijiye)",
    r"don'?t come", r"mat aao", r"mat aana", r"ghar (?:pe|par) nahi", r"ghar mein nahi",
    r"nahi rahunga", r"nahi rahungi", r"nahi rahung[ai]", r"बाहर", r"घर (?:पर|पे) नहीं",
    r"नहीं रहूँगा", r"नहीं रहूंगा", r"नहीं रहूँगी", r"मत आ",
)

_URGENT_PATTERNS = (
    r"burning", r"\bburns?\b", r"smoke", r"smoking", r"spark", r"short[- ]?circuit", r"\bfire\b",
    r"\bshock\b", r"current lag", r"shock lag", r"जल(?:ने|ता|ती|न)", r"धुआ", r"आग", r"चिंगारी",
    r"स्पार्क", r"शॉक", r"करंट", r"जलन", r"बर्निंग",
)

_URGENT_REASON = "burning smell / smoke / sparks can mean a fire or electric-shock hazard"

_SEP = r"(?:\s*(?:to|till|until|se|से|-|–|—|~)\s*)"
_SUF = r"(?:\s*(?:am|a\.m\.|pm|p\.m\.|baje|बजे|o'?clock))?"

_RANGE_RULES: list[tuple[str, re.Pattern[str]]] = [

    ("14:00-16:00", re.compile(r"(?<![\d:])(?:2|02|14)(?::00)?" + _SUF + _SEP + r"(?:4|04|16)(?::00)?" + _SUF + r"(?![\d:])")),
    ("16:00-18:00", re.compile(r"(?<![\d:])(?:4|04|16)(?::00)?" + _SUF + _SEP + r"(?:6|06|18)(?::00)?" + _SUF + r"(?![\d:])")),
    ("11:00-13:00", re.compile(r"(?<![\d:])11(?::00)?" + _SUF + _SEP + r"(?:1|01|13)(?::00)?" + _SUF + r"(?![\d:])")),
    ("09:00-11:00", re.compile(r"(?<![\d:])(?:9|09)(?::00)?" + _SUF + _SEP + r"11(?::00)?" + _SUF + r"(?![\d:])")),
]

_MERIDIEM_RE = re.compile(
    r"(?<![\d:])(\d{1,2})(?::00)?\s*(am|a\.m\.|pm|p\.m\.|baje|बजे|o'?clock)(?![\w])", re.I
)
_PERIOD_HOUR_RE = re.compile(
    r"(subah|सुबह|morning|dopahar|दोपहर|afternoon|after\s+lunch|lunch\s+ke\s+baad|lunch\s+ke\s+bad|"
    r"shaam|शाम|evening)\s*(?:mein|me|at|around|by|se|के|में)?\s*(\d{1,2})(?::00)?\s*(?:baje|बजे|am|pm|o'?clock)?",
    re.I,
)
_PERIOD_WORDS: list[tuple[str, tuple[str, ...]]] = [
    ("afternoon", ("after lunch", "after-lunch", "lunch ke baad", "lunch ke bad", "लंच के बाद", "दोपहर", "dopahar", "afternoon", "after noon", "noon", "after 12")),
    ("morning", ("morning", "subah", "सुबह", "savere", "सवेरे")),
    ("evening", ("evening", "shaam", "sham", "शाम")),
]
_VAGUE_WORDS = (
    "anytime", "any time", "whenever", "jab bhi", "कभी भी", "kabhi bhi", "koi bhi", "anything",
    "doesn't matter", "doesnt matter", "don't know", "dont know", "not sure", "maybe", "around",
    "later", "baad me", "बाद में", "pata nahi", "पता नहीं", "either", "whatever", "flexible",
    "no preference", "koi preference nahi",
)

def _hour_to_slot(hour: int, meridiem: str | None) -> str | None:
    meridiem = (meridiem or "").lower().replace(".", "")
    if meridiem in {"am"}:
        return {9: "09:00-11:00", 10: "09:00-11:00", 11: "11:00-13:00"}.get(hour)
    if meridiem in {"pm"}:
        return {12: "11:00-13:00", 1: "11:00-13:00", 2: "14:00-16:00", 3: "14:00-16:00",
                4: "16:00-18:00", 5: "16:00-18:00", 6: "16:00-18:00"}.get(hour)

    return {
        9: "09:00-11:00", 10: "09:00-11:00", 11: "11:00-13:00", 12: "11:00-13:00", 1: "11:00-13:00",
        2: "14:00-16:00", 3: "14:00-16:00", 4: "16:00-18:00", 5: "16:00-18:00", 6: "16:00-18:00",
    }.get(hour)

def parse_slot(text: str | None) -> dict[str, Any]:
    raw_text = clean_text(text)
    low = raw_text.lower()
    if not low:
        return {"slot": None, "confidence": "none", "raw": None, "vague_period": None}

    for slot, pattern in _RANGE_RULES:
        m = pattern.search(low)
        if m:
            return {"slot": slot, "confidence": "exact", "raw": m.group(0).strip(), "vague_period": None}

    m = _PERIOD_HOUR_RE.search(low)
    if m:
        period = m.group(1).lower()
        hour = int(m.group(2))
        if period in {"subah", "सुबह", "morning"}:
            slot = {9: "09:00-11:00", 10: "09:00-11:00", 11: "11:00-13:00"}.get(hour)
        elif period in {"dopahar", "दोपहर", "afternoon", "after lunch"} or period.startswith("lunch"):
            slot = {12: "11:00-13:00", 1: "11:00-13:00", 2: "14:00-16:00", 3: "14:00-16:00",
                    4: "16:00-18:00", 5: "16:00-18:00", 6: "16:00-18:00"}.get(hour)
        else:
            slot = {4: "16:00-18:00", 5: "16:00-18:00", 6: "16:00-18:00"}.get(hour)
        if slot:
            return {"slot": slot, "confidence": "exact", "raw": m.group(0).strip(), "vague_period": None}

    m = _MERIDIEM_RE.search(low)
    if m:
        slot = _hour_to_slot(int(m.group(1)), m.group(2))
        if slot:
            return {"slot": slot, "confidence": "exact", "raw": m.group(0).strip(), "vague_period": None}

    vague_period = None
    for period, words in _PERIOD_WORDS:
        if any(w in low for w in words):
            vague_period = period
            break
    if vague_period or any(w in low for w in _VAGUE_WORDS):
        return {"slot": None, "confidence": "vague", "raw": raw_text, "vague_period": vague_period}

    return {"slot": None, "confidence": "none", "raw": None, "vague_period": None}

_APPLIANCE_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("washing_machine", (r"washing[\s-]*machine", r"\bwasher\b", r"वॉशिंग\s*मशीन", r"वाशिंग\s*मशीन", r"कपड़े\s*धोने")),
    ("refrigerator", (r"refrigerator", r"\bfridge\b", r"फ्रिज", r"फ्रिज़", r"रेफ्रिजरेटर")),
    ("air_conditioner", (r"air[\s-]*conditioner", r"\ba\.?c\.?\b", r"एसी", r"ए\.सी")),
    ("microwave", (r"microwave", r"माइक्रोवेव", r"\boven\b", r"ओवन")),
    ("water_heater", (r"geyser", r"water\s+heater", r"गीजर")),
    ("chimney", (r"chimney", r"चिमनी")),
    ("dishwasher", (r"dish[\s-]*washer", r"डिशवॉशर")),
    ("television", (r"\btv\b", r"television", r"टीवी")),
]

_SYMPTOM_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("burning smell", (r"burning", r"smoke", r"जल(?:ने|ता|ती|न)", r"धुआ", r"बर्निंग")),
    ("not cooling", (r"not\s+cool(?:ing)?", r"no\s+cooling", r"cool(?:ing)?\s+nahi", r"thanda\s+nahi", r"ठंडा\s+नहीं", r"कूलिंग\s+(?:नहीं|नही)", r"ठंडा\s+नही")),
    ("not spinning", (r"not\s+spin(?:ning)?", r"spin(?:ning)?\s+(?:nahi|नहीं)", r"not\s+rotat", r"nahi\s+ghoom", r"नहीं\s+घूम")),
    ("not draining water", (r"not\s+drain", r"drain(?:ing)?\s+(?:nahi|नहीं)", r"water\s+not\s+drain", r"pani\s+nahi\s+nikal", r"पानी\s+नहीं\s+निकल")),
    ("not heating", (r"not\s+heat", r"heat(?:ing)?\s+(?:nahi|नहीं)", r"garam\s+nahi", r"गरम\s+नहीं")),
    ("leaking", (r"leak", r"टपक", r"रिस(?:ाव|ना)", r"pani\s+aa\s+raha")),
    ("making unusual noise", (r"\bnois(?:e|y)\b", r"loud\s+(?:sound|noise)", r"aawaz", r"आवाज", r"शोर")),
    ("not working properly", (r"not\s+work", r"not\s+turning\s+on", r"not\s+start", r"nahi\s+chal", r"theek\s+nahi", r"theek\s+se\s+nahi", r"ठीक\s+नहीं", r"काम\s+नहीं\s+कर", r"kharab", r"खराब", r"band\s+hai", r"बंद\s+है")),
]

def detect_appliance(text_low: str) -> str | None:
    for appliance, patterns in _APPLIANCE_PATTERNS:
        if any(re.search(p, text_low) for p in patterns):
            return appliance
    return None

def detect_problem(text_low: str) -> str | None:
    for problem, patterns in _SYMPTOM_RULES:
        if any(re.search(p, text_low) for p in patterns):
            return problem
    return None

_Q_START_RE = re.compile(
    r"^(?:how|what|what's|whats|when|where|why|who|whom|whose|which|do|does|did|can|could|will|would|"
    r"should|shall|is|are|was|were|have|has|may|might|kitna|kitne|kitni|kya|kab|kahan|kahaan|kaise|"
    r"kyun|kyu|kis|kaunsa|konsa|kaun)(?![\w])",
    re.I,
)
_Q_START_HI = ("कितन", "क्या", "कब", "कहाँ", "कहां", "कैसे", "क्यों", "किस", "कौन")

def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?।])\s+", clean_text(text)) if s.strip()]

def is_question_sentence(sentence: str) -> bool:
    s = sentence.strip()
    if not s:
        return False
    if s.endswith("?"):
        return True
    if _Q_START_RE.match(s):
        return True
    return s.startswith(_Q_START_HI)

def extract_question(text: str) -> str | None:
    questions = [s for s in split_sentences(text) if is_question_sentence(s)]
    return " ".join(questions) if questions else None

_EN_LANDMARK_RE = re.compile(
    r"\b(near|opposite|behind|beside|next\s+to|in\s+front\s+of|close\s+to|across\s+from)\b", re.I
)
_W = r"[\w\u0900-\u097F']+"
_HI_LANDMARK_RE = re.compile(
    r"(" + _W + r"(?:\s+" + _W + r"){0,4})\s+(ke\s+paas|ke\s+samne|ke\s+saamne|ke\s+peeche|ke\s+piche|"
    r"ke\s+bagal(?:\s+mein)?|ke\s+nazdeek|ke\s+kareeb|के\s+पास|के\s+सामने|के\s+पीछे|के\s+बगल(?:\s+में)?|"
    r"के\s+नज़दीक|के\s+करीब|के\s+आगे)",
    re.I,
)
_TIME_TAIL_CUTS = (
    re.compile(r",?\s+and\s+(?=(?:tomorrow|today|subah|shaam|morning|afternoon|evening|anytime|after\s+lunch|\d))", re.I),
    re.compile(r",\s*(?=(?:tomorrow|subah|shaam|morning|afternoon|evening|anytime|after\s+lunch|\d{1,2}\s*(?:to|-|se|am|pm|baje|बजे)))", re.I),
)

def extract_landmark(text: str | None) -> str | None:
    raw = clean_text(text)
    if not raw:
        return None

    m = _EN_LANDMARK_RE.search(raw)
    if m:
        tail = raw[m.start():].strip().rstrip(" .!?;")
        for cut in _TIME_TAIL_CUTS:
            mm = cut.search(tail)
            if mm and mm.start() > 0:
                tail = tail[: mm.start()].rstrip(" ,;-")
                break
        tail = clean_text(tail)
        return tail[:1].upper() + tail[1:] if tail else None

    m = _HI_LANDMARK_RE.search(raw)
    if m:
        before = m.group(1).split()
        fillers = {"main", "mein", "me", "i", "we", "my", "mera", "meri", "hamara", "humara", "hum", "is",
                   "it", "its", "rehta", "rehti", "hoon", "hu", "live", "living", "मैं", "मेरा", "मेरी", "हम"}
        while before and before[0].lower().strip("',") in fillers:
            before.pop(0)
        landmark = " ".join(before[-4:] + [m.group(2)])
        return clean_text(landmark)
    return None

_CONFIRM_PATTERNS = (r"\bconfirm\b", r"^yes\b", r"^yeah\b", r"^yep\b", r"^ok(?:ay)?\b", r"^sure\b",
                     r"^haan\b", r"^ha\b", r"^ji\b", r"theek hai", r"thik hai", r"kar do", r"kar dijiye",
                     r"हाँ", r"ठीक है", r"कर दो", r"कर दीजिए")
_RESCHEDULE_PATTERNS = (r"reschedul", r"re-schedul", r"change (?:the )?(?:time|slot|date|visit)", r"change.*slot",
                        r"different (?:time|slot|day|date)", r"another (?:day|time|slot)", r"shift", r"badal do",
                        r"badalna", r"time change", r"slot change", r"kisi aur din", r"kisi aur time",
                        r"रीशेड्यूल", r"समय बदल", r"तारीख बदल", r"टाइम बदल")
_CALL_CANCEL_PATTERNS = (r"\bcancel\b", r"cancel kar", r"nahi chahiye", r"mat bhejo", r"cancel karo",
                         r"कैंसिल", r"रद्द", r"नहीं चाहिए")

def classify_call_voice(text: str | None) -> CallResponseAnalysis:
    raw = clean_text(text)
    low = raw.lower()
    language = detect_language(raw)
    if not low:
        return CallResponseAnalysis(intent="unknown", confidence=0.0, language=language)
    if _any(low, _DNC_PATTERNS):
        return CallResponseAnalysis(intent="do_not_call", confidence=0.97, language=language)
    if _any(low, _RESCHEDULE_PATTERNS):
        return CallResponseAnalysis(intent="reschedule", confidence=0.9, language=language)
    if _any(low, _CALL_CANCEL_PATTERNS):
        return CallResponseAnalysis(intent="cancel", confidence=0.9, language=language)
    if _any(low, _CONFIRM_PATTERNS):
        return CallResponseAnalysis(intent="confirm", confidence=0.9, language=language)
    if is_question_sentence(raw):
        return CallResponseAnalysis(intent="question", question=raw, confidence=0.85, language=language)
    return CallResponseAnalysis(intent="unknown", confidence=0.5, language=language)

_OFFER_ACCEPT = (r"\bok\b", r"\bokay\b", r"\byes\b", r"\byeah\b", r"\bsure\b", r"\bfine\b", r"\bworks?\b",
                 r"works for me", r"theek", r"thik", r"chalega", r"chal jayega", r"kar do", r"kar dijiye",
                 r"\bhaan\b", r"\bha\b", r"\bji\b", r"ठीक", r"हाँ", r"चलेगा", r"कर दो", r"कर दीजिए")
_OFFER_DECLINE = (r"\bno\b", r"nahi", r"नहीं", r"waitlist", r"waiting list", r"not possible", r"can'?t",
                  r"don'?t want", r"koi aur", r"kuch aur", r"other slot", r"different slot", r"not workable")

def analyze_detail_message(
    text: str | None,
    expected_field: str | None = None,
) -> DetailTurnAnalysis:
    raw = clean_text(text)
    low = raw.lower()
    language = detect_language(raw)

    do_not_call = _any(low, _DNC_PATTERNS)
    urgent = _any(low, _URGENT_PATTERNS)
    cancel_intent = _any(low, _CANCEL_PATTERNS) and not do_not_call

    sentences = split_sentences(raw)
    question_sentences = [s for s in sentences if is_question_sentence(s)]
    question = " ".join(question_sentences) if question_sentences else None
    detail_sentences = [s for s in sentences if s not in question_sentences]
    details_text = clean_text(" ".join(detail_sentences)).strip(" .!?,;")
    details_low = details_text.lower()

    result: dict[str, Any] = {
        "do_not_call": do_not_call,
        "cancel_intent": cancel_intent,
        "urgent": urgent,
        "urgency_reason": _URGENT_REASON if urgent else None,
        "question": question,
        "language": language,
    }

    if details_text:
        appliance = detect_appliance(details_low)
        problem = detect_problem(details_low)
        if problem is None and appliance is not None:
            problem = details_text
        if problem is None and expected_field == "problem" and not (cancel_intent or do_not_call):
            problem = details_text
        if problem is not None:
            result["problem"] = problem
            result["problem_raw"] = re.split(r"[,.;]|।", details_text)[0].strip()
            result["appliance"] = appliance or "unknown"

        landmark = extract_landmark(details_text)
        slot_info = parse_slot(details_text)
        exact_slot = slot_info["slot"] if slot_info["confidence"] == "exact" else None

        if landmark is None and expected_field == "landmark":

            if exact_slot is None and slot_info["confidence"] != "vague":
                landmark = details_text
        if landmark is not None:
            result["landmark"] = landmark

        if exact_slot is not None:
            result["preferred_slot"] = exact_slot
            result["slot_confidence"] = "exact"

            result["preferred_time_raw"] = details_text
        elif slot_info["confidence"] == "vague":
            result["slot_confidence"] = "vague"
            result["vague_period"] = slot_info["vague_period"]
            result["preferred_time_raw"] = details_text or raw
        elif expected_field in {"slot", "clarify"}:
            result["slot_confidence"] = "vague"
            result["preferred_time_raw"] = details_text

    if expected_field == "slot_offer":
        slot_info = parse_slot(raw)
        has_exact = slot_info["confidence"] == "exact" and not do_not_call and not cancel_intent
        negative = _any(low, _OFFER_DECLINE)
        positive = _any(low, _OFFER_ACCEPT)
        if has_exact and not negative:
            result["offer_response"] = "accept"
        elif negative and not has_exact:
            result["offer_response"] = "decline"
        elif positive and not negative:
            result["offer_response"] = "accept"
        elif negative:
            result["offer_response"] = "decline"
        else:
            result["offer_response"] = "unclear"
        if has_exact:
            result["preferred_slot"] = slot_info["slot"]
            result["slot_confidence"] = "exact"
            result["preferred_time_raw"] = raw

    return DetailTurnAnalysis(**result)
