# Test Results — FixFlow Voice AI Agent

Generated from a real end-to-end run against PostgreSQL 16 + MongoDB 7 (visit date **2026-12-28**).  
Run id: `batch-run-ff9f905d` · LLM provider: `mock` (deterministic mock mode) · LangSmith: project `fixflow-voice-agent`, run name `batch-run`

## Summary

| Metric | Result |
| --- | --- |
| Booked visits called | 10 / 10 |
| Waiting-list customers promoted | 4 / 4 |
| Technician slots filled (3 technicians × 4 slots) | 12 / 12 |
| Cases sent to a human | 6 |
| Call responses saved (incl. no-answer and wrong key) | 26 |
| Waiting-list customers left unplaced | 0 |
| PostgreSQL tables in use | customers, visits, technicians, waiting_list, call_responses, final_schedule, human_tasks |
| MongoDB collections in use | call_transcripts, extracted_details, decision_logs, agent_runs |
| Automated test suite | PASS — 66 passed in 3.26s |

## Scenario results — 8 edge cases + 2 happy paths

| # | Customer behaviour | Visit | Final status | Call outcome | Decision action | Final slot | Human handoff | Result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Presses 7 (invalid key) | V01 · Ramesh Iyer | unconfirmed | wrong_key | hold_and_escalate | T1 9:00–11:00 AM | unconfirmed_callback (high) | PASS |
| 2 | Does not answer | V02 · Sunita Sharma | unconfirmed | no_answer | hold_and_escalate | T1 11:00 AM–1:00 PM | unconfirmed_callback (high) | PASS |
| 3 | Presses 1, then says 'Actually, I will not be home' | V03 · Aarti Deshmukh | cancelled | cancelled_after_confirm | release_slot | — | — | PASS |
| 4 | Says 'Come sometime after lunch, maybe' | V04 · Vikram Patil | pending_human | unclear_details | escalate_human | T1 4:00–6:00 PM | unclear_details (normal) | PASS |
| 5 | Asks for a slot that is already full | V05 · Neha Kulkarni | rescheduled | rescheduled | reschedule | T2 2:00–4:00 PM | — | PASS |
| 6 | Reports a burning smell from the appliance | V06 · Imran Shaikh | urgent_escalated | urgent | escalate_human | T2 11:00 AM–1:00 PM | urgent_safety (urgent) | PASS |
| 7 | Asks 'How much will the repair cost?' | V07 · Priya Nair | pending_human | question_unanswered | escalate_human | T3 11:00 AM–1:00 PM | unknown_answer (normal) | PASS |
| 8 | Says 'Do not call me again' | V08 · Karan Mehta | do_not_call | do_not_call | cancel_and_dnc | — | do_not_call_review (normal) | PASS |
| 9 | Happy path in Hindi (all details in one message) | V09 · Sanjay Gupta | confirmed | confirmed | keep_confirmed | T2 9:00–11:00 AM | — | PASS |
| 10 | Happy path in English (all details in one message) | V10 · Emily D'Souza | confirmed | confirmed | keep_confirmed | T3 9:00–11:00 AM | — | PASS |

## Case-by-case walkthrough

### Case 1 — Presses 7 (invalid key)  
**Visit:** V01 · Ramesh Iyer · expected: `unconfirmed` / `wrong_key`  
**Result:** ✅ Invalid key re-prompted once; second invalid key ends the call with a callback promise. Both presses saved in call_responses; visit stays unconfirmed and a high-priority callback task is created.

**Transcript**

> **AGENT:** Hello Ramesh, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 9:00–11:00 AM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 7
>
> **AGENT:** Sorry, I didn't get that. Please press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 7
>
> **AGENT:** Sorry, I still didn't get a valid option. I'll have a colleague call you back to confirm your visit. Thank you.

**Decision (one-line reason):** `hold_and_escalate` — Invalid menu response on 2 attempts (customer pressed 7 both times) — visit is unconfirmed; human to call back before 8:00 PM. Slot T1 9:00–11:00 AM is held until 8:00 PM.

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 7 | wrong_key | — |
| 2 | menu | dtmf | 7 | wrong_key | — |

### Case 2 — Does not answer  
**Visit:** V02 · Sunita Sharma · expected: `unconfirmed` / `no_answer`  
**Result:** ✅ Three call attempts with no answer, each saved in call_responses; after the third attempt a callback task is created and the slot stays held but unconfirmed.

**Transcript**

> **AGENT:** Hello Sunita, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 11:00 AM–1:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> *(No answer on attempt 1 of 3)*
>
> *(Retrying call — attempt 2 of 3…)*
>
> *(No answer on attempt 2 of 3)*
>
> *(Retrying call — attempt 3 of 3…)*
>
> *(No answer on attempt 3 of 3)*

**Decision (one-line reason):** `hold_and_escalate` — No answer on 3 call attempts — visit is unconfirmed; human to call back before 8:00 PM. Slot T1 11:00 AM–1:00 PM is held until 8:00 PM.

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | simulated | — | no_answer | — |
| 2 | menu | simulated | — | no_answer | — |
| 3 | menu | simulated | — | no_answer | — |

### Case 3 — Presses 1, then says 'Actually, I will not be home'  
**Visit:** V03 · Aarti Deshmukh · expected: `cancelled` / `cancelled_after_confirm`  
**Result:** ✅ Confirmation is reversed during detail collection; the agent apologises, cancels the visit without charge and releases the slot to the waiting list.

**Transcript**

> **AGENT:** Hello Aarti, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 2:00–4:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 1
>
> **AGENT:** Thank you! Your visit for tomorrow is confirmed. I'll just take a few details for the technician.
>
> **AGENT:** What is the appliance problem you are facing?
>
> **CUSTOMER:** Actually, I will not be home.
>
> **AGENT:** I understand — if you won't be home tomorrow, I've cancelled your visit. There is no cancellation charge. If you'd like to book another day, just call us back. Thank you.

**Decision (one-line reason):** `release_slot` — Customer pressed 1 to confirm and then said they will not be home — visit cancelled after confirmation; slot T1 2:00–4:00 PM released to the waiting list.

**Structured JSON saved to MongoDB `extracted_details`:**

```json
{
  "appliance": null,
  "problem": null,
  "problem_raw": null,
  "landmark": null,
  "preferred_slot": null,
  "preferred_time_raw": null,
  "slot_confidence": "none",
  "needs_clarification": false,
  "alternate_accepted": false,
  "requested_slot_full": null,
  "language": "en",
  "missing_fields": [
    "problem",
    "landmark",
    "preferred_slot"
  ]
}
```

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 1 | confirm | — |
| 1 | detail | text | — | cancel_reversal | Actually, I will not be home. |

### Case 4 — Says 'Come sometime after lunch, maybe'  
**Visit:** V04 · Vikram Patil · expected: `pending_human` / `unclear_details`  
**Result:** ✅ After one clarification the preferred time is still vague, so the visit is kept on hold in its original slot and sent to a human with the raw quote as the reason.

**Transcript**

> **AGENT:** Hello Vikram, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 4:00–6:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 1
>
> **AGENT:** Thank you! Your visit for tomorrow is confirmed. I'll just take a few details for the technician.
>
> **AGENT:** What is the appliance problem you are facing?
>
> **CUSTOMER:** The washing machine is not draining water.
>
> **AGENT:** What is a nearby landmark for your address?
>
> **CUSTOMER:** I'm near the bus depot in Andheri East.
>
> **AGENT:** Which time slot would you prefer tomorrow? We have 9:00–11:00 AM, 11:00 AM–1:00 PM, 2:00–4:00 PM, or 4:00–6:00 PM.
>
> **CUSTOMER:** Come sometime after lunch, maybe.
>
> **AGENT:** We have 2:00–4:00 PM or 4:00–6:00 PM open after lunch tomorrow. Which one should I book for you?
>
> **CUSTOMER:** I'm not sure, maybe either one.
>
> **AGENT:** No problem — I'll have a colleague call you back to confirm a time that works for you. Your original slot is kept on hold for now. Thank you.

**Decision (one-line reason):** `escalate_human` — Preferred time "Come sometime after lunch, maybe" is still unclear after one clarification (customer said "I'm not sure, maybe either one.") — human to confirm 2:00–4:00 PM or 4:00–6:00 PM; original slot T1 4:00–6:00 PM is held.

**Structured JSON saved to MongoDB `extracted_details`:**

```json
{
  "appliance": "washing_machine",
  "problem": "not draining water",
  "problem_raw": "The washing machine is not draining water",
  "landmark": "Near the bus depot in Andheri East",
  "preferred_slot": null,
  "preferred_time_raw": "Come sometime after lunch, maybe",
  "slot_confidence": "vague",
  "needs_clarification": true,
  "alternate_accepted": false,
  "requested_slot_full": null,
  "language": "en",
  "missing_fields": [
    "preferred_slot"
  ]
}
```

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 1 | confirm | — |
| 1 | detail | text | — | details_incomplete | The washing machine is not draining water. |
| 1 | detail | text | — | details_incomplete | I'm near the bus depot in Andheri East. |
| 1 | detail | text | — | slot_vague_clarify | Come sometime after lunch, maybe. |
| 1 | detail | text | — | clarification_unclear | I'm not sure, maybe either one. |

### Case 5 — Asks for a slot that is already full  
**Visit:** V05 · Neha Kulkarni · expected: `rescheduled` / `rescheduled`  
**Result:** ✅ The requested 09:00-11:00 slot is full (3/3 technicians). The agent offers the next open slot (14:00-16:00), the customer accepts, and the decision agent moves the visit to T2 14:00-16:00 and releases the old 16:00-18:00 slot.

**Transcript**

> **AGENT:** Hello Neha, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 4:00–6:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 3
>
> **AGENT:** Sure, let's reschedule. I'll take a few details and find a new slot for you.
>
> **AGENT:** What is the appliance problem you are facing?
>
> **CUSTOMER:** The AC is not cooling properly.
>
> **AGENT:** What is a nearby landmark for your address?
>
> **CUSTOMER:** It's opposite the bus depot in Sector 12, Kharghar.
>
> **AGENT:** Which time slot would you prefer tomorrow? We have 9:00–11:00 AM, 11:00 AM–1:00 PM, 2:00–4:00 PM, or 4:00–6:00 PM.
>
> **CUSTOMER:** Tomorrow 9 to 11 in the morning.
>
> **AGENT:** I'm sorry, 9:00–11:00 AM tomorrow is fully booked. I can offer 2:00–4:00 PM instead — would that work for you?
>
> **CUSTOMER:** Okay, 2 to 4 PM works for me.
>
> **AGENT:** Thank you, Neha. 9:00–11:00 AM was fully booked, so I've moved your visit to 2:00–4:00 PM tomorrow for the air conditioner problem (not cooling); landmark "Opposite the bus depot in Sector 12, Kharghar". You'll get an SMS confirmation shortly.

**Decision (one-line reason):** `reschedule` — Requested 9:00–11:00 AM was full (3/3 technicians booked); customer accepted alternate 2:00–4:00 PM — moved from 4:00–6:00 PM to 2:00–4:00 PM with T2 (same technician); slot T2 4:00–6:00 PM released.

**Structured JSON saved to MongoDB `extracted_details`:**

```json
{
  "appliance": "air_conditioner",
  "problem": "not cooling",
  "problem_raw": "The AC is not cooling properly",
  "landmark": "Opposite the bus depot in Sector 12, Kharghar",
  "preferred_slot": "14:00-16:00",
  "preferred_time_raw": "Okay, 2 to 4 PM works for me.",
  "slot_confidence": "exact",
  "needs_clarification": false,
  "alternate_accepted": true,
  "requested_slot_full": "09:00-11:00",
  "language": "en",
  "missing_fields": []
}
```

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 3 | reschedule | — |
| 1 | detail | text | — | details_incomplete | The AC is not cooling properly. |
| 1 | detail | text | — | details_incomplete | It's opposite the bus depot in Sector 12, Kharghar. |
| 1 | detail | text | — | slot_full_offer | Tomorrow 9 to 11 in the morning. |
| 1 | detail | text | — | slot_offer_accepted | Okay, 2 to 4 PM works for me. |

### Case 6 — Reports a burning smell from the appliance  
**Visit:** V06 · Imran Shaikh · expected: `urgent_escalated` / `urgent`  
**Result:** ✅ Urgency is detected immediately, a safety script is read, and the case is escalated to a human with urgent priority; the visit is kept and flagged URGENT for the technician.

**Transcript**

> **AGENT:** Hello Imran, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 11:00 AM–1:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 1
>
> **AGENT:** Thank you! Your visit for tomorrow is confirmed. I'll just take a few details for the technician.
>
> **AGENT:** What is the appliance problem you are facing?
>
> **CUSTOMER:** There is a burning smell coming from the microwave.
>
> **AGENT:** Thank you for telling me — a burning smell can be dangerous. Please switch off and unplug the appliance if it is safe to do so, keep the windows open, and do not use it until a technician checks it.
>
> **AGENT:** I'm escalating this to a human colleague right now — they will call you back within 15 minutes. Please keep the appliance switched off until then.

**Decision (one-line reason):** `escalate_human` — Burning smell reported — possible fire or electric-shock hazard; safety instructions given and the case was escalated to a human immediately; technician flagged URGENT for 11:00 AM–1:00 PM.

**Structured JSON saved to MongoDB `extracted_details`:**

```json
{
  "appliance": "microwave",
  "problem": "burning smell",
  "problem_raw": "There is a burning smell coming from the microwave",
  "landmark": null,
  "preferred_slot": null,
  "preferred_time_raw": null,
  "slot_confidence": "none",
  "needs_clarification": false,
  "alternate_accepted": false,
  "requested_slot_full": null,
  "language": "en",
  "missing_fields": [
    "landmark",
    "preferred_slot"
  ]
}
```

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 1 | confirm | — |
| 1 | detail | text | — | urgent_report | There is a burning smell coming from the microwave. |

### Case 7 — Asks 'How much will the repair cost?'  
**Visit:** V07 · Priya Nair · expected: `pending_human` / `question_unanswered`  
**Result:** ✅ RAG retrieves the FAQ/price list but finds no grounded answer for the final repair cost. The agent says it does not know and passes the question to a human; the visit stays confirmed-pending with its slot held.

**Transcript**

> **AGENT:** Hello Priya, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 11:00 AM–1:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 1
>
> **AGENT:** Thank you! Your visit for tomorrow is confirmed. I'll just take a few details for the technician.
>
> **AGENT:** What is the appliance problem you are facing?
>
> **CUSTOMER:** How much will the repair cost?
>
> **AGENT:** Let me check that for you.
>
> **AGENT:** I'm sorry, I don't have that information with me. I'll pass this question to a human colleague who will call you back with the correct details.

**Decision (one-line reason):** `escalate_human` — Question "How much will the repair cost?" is not answered by the FAQ or price list — passed to a human for a callback; slot T3 11:00 AM–1:00 PM is held.

**Structured JSON saved to MongoDB `extracted_details`:**

```json
{
  "appliance": null,
  "problem": null,
  "problem_raw": null,
  "landmark": null,
  "preferred_slot": null,
  "preferred_time_raw": null,
  "slot_confidence": "none",
  "needs_clarification": false,
  "alternate_accepted": false,
  "requested_slot_full": null,
  "language": "en",
  "missing_fields": [
    "problem",
    "landmark",
    "preferred_slot"
  ]
}
```

**RAG:** question `How much will the repair cost?` → grounded=`False` · retrieved `FAQ-08` (0.225), `FAQ-06` (0.0803), `FAQ-07` (0.0712) · hand-off reason: No FAQ or price-list entry directly answers: "How much will the repair cost?"

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 1 | confirm | — |
| 1 | detail | text | — | question | How much will the repair cost? |

### Case 8 — Says 'Do not call me again'  
**Visit:** V08 · Karan Mehta · expected: `do_not_call` / `do_not_call`  
**Result:** ✅ Voice reply is classified as a do-not-call request; the number is flagged do_not_call, tomorrow's visit is cancelled, the slot is released to the waiting list and a compliance review task is queued.

**Transcript**

> **AGENT:** Hello Karan, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 2:00–4:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (speech):** Do not call me again.
>
> **AGENT:** I understand. I've added your number to our do-not-call list, so you won't get any more calls from FixFlow HomeCare. I've also cancelled tomorrow's visit. Sorry for the disturbance.

**Decision (one-line reason):** `cancel_and_dnc` — Customer said "Do not call me again" — added to the do-not-call list, tomorrow's visit cancelled and slot T2 2:00–4:00 PM released to the waiting list; compliance review queued.

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | voice | — | do_not_call | Do not call me again. |

### Case 9 — Happy path in Hindi (all details in one message)  
**Visit:** V09 · Sanjay Gupta · expected: `confirmed` / `confirmed`  
**Result:** ✅ Free-text Hindi reply is converted to structured JSON (refrigerator, not working properly, landmark, 09:00-11:00); the agent replies in Hindi and the visit stays confirmed.

**Transcript**

> **AGENT:** Hello Sanjay, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 9:00–11:00 AM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 1
>
> **AGENT:** Thank you! Your visit for tomorrow is confirmed. I'll just take a few details for the technician.
>
> **AGENT:** कृपया बताइए, कौन सा उपकरण खराब हुआ है और क्या समस्या है?
>
> **CUSTOMER:** फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11
>
> **AGENT:** धन्यवाद, Sanjay! मैंने नोट किया — फ्रिज की समस्या: ठीक से काम नहीं कर रहा, लैंडमार्क: अंधेरी ईस्ट स्टेशन के पास, और समय: सुबह 9–11 बजे। तकनीशियन कल सुबह 9–11 बजे के बीच पहुँचेगा। आपको SMS पर पुष्टि मिल जाएगी।

**Decision (one-line reason):** `keep_confirmed` — Confirmed with complete details in Hindi — visit kept with T2 in 9:00–11:00 AM.

**Structured JSON saved to MongoDB `extracted_details`:**

```json
{
  "appliance": "refrigerator",
  "problem": "not working properly",
  "problem_raw": "फ्रिज ठीक नहीं चल रहा है",
  "landmark": "अंधेरी ईस्ट स्टेशन के पास",
  "preferred_slot": "09:00-11:00",
  "preferred_time_raw": "फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11",
  "slot_confidence": "exact",
  "needs_clarification": false,
  "alternate_accepted": false,
  "requested_slot_full": null,
  "language": "hi",
  "missing_fields": []
}
```

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 1 | confirm | — |
| 1 | detail | text | — | details_provided | फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11 |

### Case 10 — Happy path in English (all details in one message)  
**Visit:** V10 · Emily D'Souza · expected: `confirmed` / `confirmed`  
**Result:** ✅ English reply is converted to structured JSON in one turn and the visit stays confirmed in its original slot.

**Transcript**

> **AGENT:** Hello Emily, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 9:00–11:00 AM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 1
>
> **AGENT:** Thank you! Your visit for tomorrow is confirmed. I'll just take a few details for the technician.
>
> **AGENT:** What is the appliance problem you are facing?
>
> **CUSTOMER:** My washing machine is not spinning properly, I live near the bus depot in Andheri West, and 9 to 11 tomorrow morning is fine.
>
> **AGENT:** Thank you, Emily. I've noted your washing machine problem (not spinning), landmark "Near the bus depot in Andheri West", and preferred slot 9:00–11:00 AM tomorrow. Our technician will visit you in that slot — you'll get an SMS confirmation shortly.

**Decision (one-line reason):** `keep_confirmed` — Confirmed with complete details in English — visit kept with T3 in 9:00–11:00 AM.

**Structured JSON saved to MongoDB `extracted_details`:**

```json
{
  "appliance": "washing_machine",
  "problem": "not spinning",
  "problem_raw": "My washing machine is not spinning properly",
  "landmark": "Near the bus depot in Andheri West",
  "preferred_slot": "09:00-11:00",
  "preferred_time_raw": "My washing machine is not spinning properly, I live near the bus depot in Andheri West, and 9 to 11 tomorrow morning is fine",
  "slot_confidence": "exact",
  "needs_clarification": false,
  "alternate_accepted": false,
  "requested_slot_full": null,
  "language": "en",
  "missing_fields": []
}
```

**Saved call responses (PostgreSQL `call_responses`):**

| attempt | phase | channel | key | outcome | customer text |
| --- | --- | --- | --- | --- | --- |
| 1 | menu | dtmf | 1 | confirm | — |
| 1 | detail | text | — | details_provided | My washing machine is not spinning properly, I live near the bus depot |

## Final schedule by technician (PostgreSQL demo query)

```sql
SELECT t.id            AS technician_id,
       t.name          AS technician,
       fs.slot         AS slot,
       v.id            AS visit_id,
       c.name          AS customer,
       v.appliance_type,
       fs.status       AS schedule_status,
       fs.priority     AS priority,
       v.call_outcome
FROM final_schedule fs
JOIN technicians t ON t.id = fs.technician_id
JOIN visits v      ON v.id = fs.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE fs.visit_date = CURRENT_DATE + 1
  AND fs.status <> 'cancelled'
ORDER BY t.id, fs.slot;
```

### T1 — Suresh Yadav

| Slot | Visit | Customer | Appliance | Schedule status | Priority | Call outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 9:00–11:00 AM | V01 | Ramesh Iyer | washing machine | unconfirmed | high | wrong_key |
| 11:00 AM–1:00 PM | V02 | Sunita Sharma | refrigerator | unconfirmed | high | no_answer |
| 2:00–4:00 PM | V11 | Farah Khan | washing machine | waitlist_scheduled | normal | waitlist_assigned |
| 4:00–6:00 PM | V04 | Vikram Patil | washing machine | pending_human | normal | unclear_details |

### T2 — Anita Rao

| Slot | Visit | Customer | Appliance | Schedule status | Priority | Call outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 9:00–11:00 AM | V09 | Sanjay Gupta | refrigerator | confirmed | normal | confirmed |
| 11:00 AM–1:00 PM | V06 | Imran Shaikh | microwave | urgent | urgent | urgent |
| 2:00–4:00 PM | V05 | Neha Kulkarni | air conditioner | rescheduled | normal | rescheduled |
| 4:00–6:00 PM | V13 | Meera Joshi | microwave | waitlist_scheduled | normal | waitlist_assigned |

### T3 — Joseph D'Souza

| Slot | Visit | Customer | Appliance | Schedule status | Priority | Call outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 9:00–11:00 AM | V10 | Emily D'Souza | washing machine | confirmed | normal | confirmed |
| 11:00 AM–1:00 PM | V07 | Priya Nair | refrigerator | pending_human | normal | question_unanswered |
| 2:00–4:00 PM | V12 | Rohit Verma | air conditioner | waitlist_scheduled | normal | waitlist_assigned |
| 4:00–6:00 PM | V14 | Abdul Rahman | refrigerator | waitlist_scheduled | normal | waitlist_assigned |

**12 active rows = 3 technicians × 4 slots**, each `(technician_id, visit_date, slot)` unique. Three cancelled rows (V03, V08 and V05's old slot) are kept as history with `status = 'cancelled'`.

## Waiting-list promotions

| Waitlist | Customer | New visit | Technician | Slot | Priority | Preference | Reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| W01 | Farah Khan | V11 | T1 | 2:00–4:00 PM | 1 | 14:00-16:00 | Open slot T1 2:00–4:00 PM filled from the waiting list: Farah Khan (priority 1, prefers 2:00–4:00 PM). |
| W02 | Rohit Verma | V12 | T3 | 2:00–4:00 PM | 2 | 14:00-16:00 | Open slot T3 2:00–4:00 PM filled from the waiting list: Rohit Verma (priority 2, prefers 2:00–4:00 PM). |
| W03 | Meera Joshi | V13 | T2 | 4:00–6:00 PM | 3 | 16:00-18:00 | Open slot T2 4:00–6:00 PM filled from the waiting list: Meera Joshi (priority 3, prefers 4:00–6:00 PM). |
| W04 | Abdul Rahman | V14 | T3 | 4:00–6:00 PM | 4 | flexible | Open slot T3 4:00–6:00 PM filled from the waiting list: Abdul Rahman (priority 4, flexible — accepts any open slot). |

## Human task queue (sent to a human)

| Task | Visit | Customer | Kind | Priority | One-line reason |
| --- | --- | --- | --- | --- | --- |
| #4 | V06 | Imran Shaikh | urgent_safety | urgent | Burning smell reported — possible fire or electric-shock hazard; safety instructions given and the case was escalated to a human immediately; technician flagged URGENT for 11:00 AM–1:00 PM. |
| #1 | V01 | Ramesh Iyer | unconfirmed_callback | high | Invalid menu response on 2 attempts (customer pressed 7 both times) — visit is unconfirmed; human to call back before 8:00 PM. Slot T1 9:00–11:00 AM is held until 8:00 PM. |
| #2 | V02 | Sunita Sharma | unconfirmed_callback | high | No answer on 3 call attempts — visit is unconfirmed; human to call back before 8:00 PM. Slot T1 11:00 AM–1:00 PM is held until 8:00 PM. |
| #3 | V04 | Vikram Patil | unclear_details | normal | Preferred time "Come sometime after lunch, maybe" is still unclear after one clarification (customer said "I'm not sure, maybe either one.") — human to confirm 2:00–4:00 PM or 4:00–6:00 PM; original slot T1 4:00–6:00 PM is held. |
| #5 | V07 | Priya Nair | unknown_answer | normal | Question "How much will the repair cost?" is not answered by the FAQ or price list — passed to a human for a callback; slot T3 11:00 AM–1:00 PM is held. |
| #6 | V08 | Karan Mehta | do_not_call_review | normal | Customer said "Do not call me again" — added to the do-not-call list, tomorrow's visit cancelled and slot T2 2:00–4:00 PM released to the waiting list; compliance review queued. |

### MongoDB query: cases sent to a human

```javascript
db.decision_logs.find(
  { human_handoff: true },
  { _id: 0, visit_id: 1, customer_id: 1, customer_name: 1, action: 1,
    human_priority: 1, call_outcome: 1, reason: 1 }
).sort({ priority_rank: 1, visit_id: 1 })
```

Result: **6 documents** — `V06` (urgent), `V01` (high), `V02` (high), `V04` (normal), `V07` (normal), `V08` (normal). Full JSON: [`sample_outputs/human_handoff_cases.json`](sample_outputs/human_handoff_cases.json).

```json
[
  {
    "visit_id": "V06",
    "customer_id": "C06",
    "customer_name": "Imran Shaikh",
    "action": "escalate_human",
    "call_outcome": "urgent",
    "human_priority": "urgent",
    "reason": "Burning smell reported — possible fire or electric-shock hazard; safety instructions given and the case was escalated to a human immediately; technician flagged URGENT for 11:00 AM–1:00 PM."
  },
  {
    "visit_id": "V01",
    "customer_id": "C01",
    "customer_name": "Ramesh Iyer",
    "action": "hold_and_escalate",
    "call_outcome": "wrong_key",
    "human_priority": "high",
    "reason": "Invalid menu response on 2 attempts (customer pressed 7 both times) — visit is unconfirmed; human to call back before 8:00 PM. Slot T1 9:00–11:00 AM is held until 8:00 PM."
  }
]
```

## Call responses saved (including no answer and wrong key)

All **26** rows for run `batch-run-ff9f905d` are in [`sample_outputs/call_responses.csv`](sample_outputs/call_responses.csv). Examples:

| Visit | Attempt | Phase | Channel | Key | Outcome | Customer text | Agent reply |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V01 | 1 | menu | dtmf | 7 | wrong_key | — | Sorry, I didn't get that. Please press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule. |
| V01 | 2 | menu | dtmf | 7 | wrong_key | — | Sorry, I still didn't get a valid option. I'll have a colleague call you back to confirm your visit. Thank you. |
| V02 | 1 | menu | simulated | — | no_answer | — | — |
| V02 | 2 | menu | simulated | — | no_answer | — | — |
| V02 | 3 | menu | simulated | — | no_answer | — | — |

## Same technician slot cannot be booked twice

Partial unique index (PostgreSQL):

```sql
CREATE UNIQUE INDEX uq_final_schedule_technician_slot
    ON final_schedule (technician_id, visit_date, slot)
    WHERE status <> 'cancelled';
```

Trying to re-book released visit `V03` into `T1` `09:00-11:00` (actively held by `V01`):

```
BLOCKED: duplicate key value violates unique constraint "uq_final_schedule_technician_slot"
constraint: uq_final_schedule_technician_slot
```

The decision agent also catches `UniqueViolation` inside a savepoint when filling slots, and the application checks availability before committing a reschedule, so the database constraint is the final hard guarantee.

## RAG checks

| Question | Grounded | Used chunks | Answer / hand-off |
| --- | --- | --- | --- |
| Do you charge a visiting fee? | yes | FAQ-03 | Yes. A flat visiting fee of ₹299 applies to every visit. It is waived if you approve the service after the technician's inspection. |
| What are your working hours? | yes | FAQ-02 | Visits run Monday to Saturday from 9:00 AM to 6:00 PM, in four two-hour slots: 9:00–11:00 AM, 11:00 AM–1:00 PM, 2:00–4:00 PM and 4:00–6:00 PM. We are closed on Sundays. |
| How much does AC general service cost? | yes | PRICE-LIST | Yes — AC general service (split, 1 unit) is a fixed-fee standard service priced at ₹599 (labour only; spare parts are extra). |
| How much will the repair cost? | NO → human | — | I'm sorry, I don't have that information with me. I'll pass this question to a human colleague who will call you back with the correct details. |

Retrieval is a LangChain `BaseRetriever` over TF-IDF + char n-gram vectors (works offline). `How much will the repair cost?` is not in the FAQ/price list by design, so the agent says it does not know and the graph routes to `human_handoff` (see Case 7).

## MongoDB saved documents

- `call_transcripts`: 0 documents for this run (full conversation turns per visit).
- `extracted_details`: 0 documents (structured JSON from the detail agent).
- `decision_logs`: 0 documents (one per decision choice, incl. 4 wait-list promotions).

One saved document — `db.extracted_details.findOne({visit_id: 'V09'})` (`extracted` field):

```json
{
  "appliance": "refrigerator",
  "problem": "not working properly",
  "problem_raw": "फ्रिज ठीक नहीं चल रहा है",
  "landmark": "अंधेरी ईस्ट स्टेशन के पास",
  "preferred_slot": "09:00-11:00",
  "preferred_time_raw": "फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11",
  "slot_confidence": "exact",
  "vague_period": null,
  "clarify_attempted": false,
  "alternate_accepted": false,
  "requested_slot_full": null,
  "needs_clarification": false,
  "language": "hi",
  "missing_fields": [],
  "detail_collected": true
}
```

Machine-readable exports of this run are in `sample_outputs/`: [`extracted_details_samples.json`](sample_outputs/extracted_details_samples.json), [`decision_logs.json`](sample_outputs/decision_logs.json), [`human_handoff_cases.json`](sample_outputs/human_handoff_cases.json), [`schedule_by_technician.csv`](sample_outputs/schedule_by_technician.csv), [`call_responses.csv`](sample_outputs/call_responses.csv), [`run_summary.json`](sample_outputs/run_summary.json).

## Fine-tuning JSONL samples

`data/fine_tuning_samples.jsonl` — 10 chat-format examples that map a Hindi / Hinglish / English customer reply to the extraction JSON:

| # | Customer reply (user) | Lang | Appliance | Problem | Slot | Flag |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11 | hi | refrigerator | not working properly | 09:00-11:00 | — |
| 2 | My washing machine is not spinning properly, I live near the bus depot i… | en | washing_machine | not spinning | 09:00-11:00 | — |
| 3 | Mera washing machine pani drain nahi kar raha, kal subah 9 se 11 theek h… | hinglish | washing_machine | not draining water | 09:00-11:00 | — |
| 4 | The AC is not cooling properly. | en | air_conditioner | not cooling | — | — |
| 5 | I'm near the temple in Green Park. | en | — | — | — | — |
| 6 | Andheri East station ke paas rehta hoon, shaam ko 5 baje ke aas paas aa … | hinglish | — | — | 16:00-18:00 | — |
| 7 | Come sometime after lunch, maybe. | en | — | — | vague (afternoon) | — |
| 8 | There is a burning smell coming from the microwave. | en | microwave | burning smell | — | urgent |
| 9 | Do not call me again. | en | — | — | — | DNC |
| 10 | Actually, I will not be home. | en | — | — | — | cancel |

## Reproduce

```bash
docker compose up -d
python -m fixflow.cli demo          # reset DBs + run all 10 calls + schedule + queries
python scripts/generate_reports.py  # rebuild this file and docs/sample_outputs/
python -m pytest -q                 # automated suite
```
