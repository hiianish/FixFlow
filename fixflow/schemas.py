from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Language = Literal["en", "hi", "hinglish", "unknown"]
SlotName = Literal["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]
SlotConfidence = Literal["exact", "vague", "none"]
VaguePeriod = Literal["morning", "afternoon", "evening"]

class CallResponseAnalysis(BaseModel):

    intent: Literal["confirm", "cancel", "reschedule", "do_not_call", "question", "unknown"] = Field(
        description="What the customer wants to do."
    )
    question: Optional[str] = Field(
        default=None, description="The customer's question, if intent is 'question'."
    )
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    language: Language = "unknown"

class DetailTurnAnalysis(BaseModel):

    do_not_call: bool = Field(default=False, description="Customer asks not to be called again.")
    cancel_intent: bool = Field(
        default=False, description="Customer says they will not be home / wants to cancel."
    )
    urgent: bool = Field(
        default=False, description="Burning smell, smoke, sparks, fire or shock risk."
    )
    urgency_reason: Optional[str] = None
    question: Optional[str] = Field(
        default=None, description="A question asked by the customer that the RAG agent should answer."
    )

    appliance: Optional[str] = Field(
        default=None,
        description="One of: refrigerator, washing_machine, air_conditioner, microwave, water_heater, chimney, dishwasher, television, unknown.",
    )
    problem: Optional[str] = Field(
        default=None, description="Short English description of the problem."
    )
    problem_raw: Optional[str] = Field(
        default=None, description="The customer's original words for the problem."
    )
    landmark: Optional[str] = Field(
        default=None, description="Nearby landmark for the address."
    )
    preferred_time_raw: Optional[str] = None
    preferred_slot: Optional[SlotName] = Field(
        default=None, description="Exact slot if the customer clearly asked for one."
    )
    slot_confidence: SlotConfidence = "none"
    vague_period: Optional[VaguePeriod] = None
    offer_response: Optional[Literal["accept", "decline", "unclear"]] = Field(
        default=None,
        description="When the agent has just offered alternative slots: did the customer accept, decline or stay unclear?",
    )

    language: Language = "unknown"

class RAGAnswer(BaseModel):

    answer: str = Field(description="Customer-facing answer.")
    grounded: bool = Field(
        description="True only if the retrieved context directly answers the question."
    )
    used_chunk_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    handoff_reason: Optional[str] = None
