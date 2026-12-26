# Call transcripts and decisions — run batch-run-4e26fcdd

## Case 1 — Presses 7 (invalid key)  (V01, Ramesh Iyer)

**Outcome:** `unconfirmed` / `wrong_key` — **Decision:** `hold_and_escalate` — Invalid menu response on 2 attempts (customer pressed 7 both times) — visit is unconfirmed; human to call back before 8:00 PM. Slot T1 9:00–11:00 AM is held until 8:00 PM.

> **AGENT:** Hello Ramesh, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 9:00–11:00 AM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 7
>
> **AGENT:** Sorry, I didn't get that. Please press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule.
>
> **CUSTOMER (keypad):** [keypad] 7
>
> **AGENT:** Sorry, I still didn't get a valid option. I'll have a colleague call you back to confirm your visit. Thank you.

## Case 2 — Does not answer  (V02, Sunita Sharma)

**Outcome:** `unconfirmed` / `no_answer` — **Decision:** `hold_and_escalate` — No answer on 3 call attempts — visit is unconfirmed; human to call back before 8:00 PM. Slot T1 11:00 AM–1:00 PM is held until 8:00 PM.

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

## Case 3 — Presses 1, then says 'Actually, I will not be home'  (V03, Aarti Deshmukh)

**Outcome:** `cancelled` / `cancelled_after_confirm` — **Decision:** `release_slot` — Customer pressed 1 to confirm and then said they will not be home — visit cancelled after confirmation; slot T1 2:00–4:00 PM released to the waiting list.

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

## Case 4 — Says 'Come sometime after lunch, maybe'  (V04, Vikram Patil)

**Outcome:** `pending_human` / `unclear_details` — **Decision:** `escalate_human` — Preferred time "Come sometime after lunch, maybe" is still unclear after one clarification (customer said "I'm not sure, maybe either one.") — human to confirm 2:00–4:00 PM or 4:00–6:00 PM; original slot T1 4:00–6:00 PM is held.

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

## Case 5 — Asks for a slot that is already full  (V05, Neha Kulkarni)

**Outcome:** `rescheduled` / `rescheduled` — **Decision:** `reschedule` — Requested 9:00–11:00 AM was full (3/3 technicians booked); customer accepted alternate 2:00–4:00 PM — moved from 4:00–6:00 PM to 2:00–4:00 PM with T2 (same technician); slot T2 4:00–6:00 PM released.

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

## Case 6 — Reports a burning smell from the appliance  (V06, Imran Shaikh)

**Outcome:** `urgent_escalated` / `urgent` — **Decision:** `escalate_human` — Burning smell reported — possible fire or electric-shock hazard; safety instructions given and the case was escalated to a human immediately; technician flagged URGENT for 11:00 AM–1:00 PM.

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

## Case 7 — Asks 'How much will the repair cost?'  (V07, Priya Nair)

**Outcome:** `pending_human` / `question_unanswered` — **Decision:** `escalate_human` — Question "How much will the repair cost?" is not answered by the FAQ or price list — passed to a human for a callback; slot T3 11:00 AM–1:00 PM is held.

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

## Case 8 — Says 'Do not call me again'  (V08, Karan Mehta)

**Outcome:** `do_not_call` / `do_not_call` — **Decision:** `cancel_and_dnc` — Customer said "Do not call me again" — added to the do-not-call list, tomorrow's visit cancelled and slot T2 2:00–4:00 PM released to the waiting list; compliance review queued.

> **AGENT:** Hello Karan, this is Meera from FixFlow HomeCare. I'm calling to confirm your appliance repair visit booked for tomorrow (2026-12-28), between 2:00–4:00 PM. Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.
>
> **CUSTOMER (speech):** Do not call me again.
>
> **AGENT:** I understand. I've added your number to our do-not-call list, so you won't get any more calls from FixFlow HomeCare. I've also cancelled tomorrow's visit. Sorry for the disturbance.

## Case 9 — Happy path in Hindi (all details in one message)  (V09, Sanjay Gupta)

**Outcome:** `confirmed` / `confirmed` — **Decision:** `keep_confirmed` — Confirmed with complete details in Hindi — visit kept with T2 in 9:00–11:00 AM.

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

## Case 10 — Happy path in English (all details in one message)  (V10, Emily D'Souza)

**Outcome:** `confirmed` / `confirmed` — **Decision:** `keep_confirmed` — Confirmed with complete details in English — visit kept with T3 in 9:00–11:00 AM.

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
