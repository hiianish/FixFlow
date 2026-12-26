from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate

CALL_MENU_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are the calling agent for FixFlow HomeCare, a home appliance repair service. "
            "You call customers to confirm tomorrow's repair visit. The recorded menu says: "
            "'Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.'\n"
            "Classify the customer's spoken reply into exactly one intent:\n"
            "- confirm: agrees to tomorrow's visit\n"
            "- cancel: wants to cancel\n"
            "- reschedule: wants a different time/day\n"
            "- do_not_call: asks not to be called again\n"
            "- question: asks a question (copy the exact question into 'question')\n"
            "- unknown: anything else\n"
            "The customer may speak English, Hindi or Hinglish; understand all three. "
            "Set confidence between 0 and 1.",
        ),
        ("human", "Visit: {visit_summary}\nCustomer said ({channel}): {customer_text}"),
    ]
)

DETAIL_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You extract structured details from one customer reply during a home-appliance repair confirmation call.\n"
            "Already known fields: {known_json}\n"
            "The agent's last question was about: {expected_field} "
            "(problem = appliance + issue; landmark = nearby landmark; slot = preferred time; "
            "clarify = customer is answering a slot clarification; slot_offer = customer is answering an offer of alternative slots).\n"
            "Valid slots: 09:00-11:00 = 9-11 AM, 11:00-13:00 = 11 AM-1 PM, 14:00-16:00 = 2-4 PM, 16:00-18:00 = 4-6 PM.\n"
            "Rules:\n"
            "- Accept English, Hindi (Devanagari) and romanised Hindi. Keep landmark and problem_raw in the customer's words; "
            "appliance and problem must be short English values (appliance one of: refrigerator, washing_machine, air_conditioner, "
            "microwave, water_heater, chimney, dishwasher, television, unknown).\n"
            "- Set preferred_slot only when the customer clearly chooses one valid slot (slot_confidence='exact'). "
            "Phrases like 'after lunch, maybe', 'morning', 'evening', 'anytime', 'not sure' are vague: "
            "slot_confidence='vague', preferred_slot=null, set vague_period when obvious.\n"
            "- If the customer says they will not be home / want to cancel, set cancel_intent=true.\n"
            "- If the customer asks not to be called again, set do_not_call=true.\n"
            "- Burning smell, smoke, sparks, fire or shock risk => urgent=true and give urgency_reason.\n"
            "- If the customer asks a question (cost, hours, policy...), copy it into 'question'. Never answer it yourself.\n"
            "- If the agent just offered alternative slots, set offer_response to accept / decline / unclear; "
            "set preferred_slot if the customer named one.\n"
            "Return only the structured JSON.",
        ),
        ("human", "Customer said: {customer_text}"),
    ]
)
