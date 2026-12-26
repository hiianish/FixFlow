from __future__ import annotations

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from fixflow.rag import RAGService, looks_like_repair_cost_question

def _rag(settings) -> RAGService:
    return RAGService(settings.faq_path, settings)

def test_faq_question_is_answered_with_citation(settings) -> None:
    answer, debug = _rag(settings).answer("Do you charge a visiting fee?")
    assert answer.grounded is True
    assert "FAQ-03" in answer.used_chunk_ids
    assert "299" in answer.answer
    assert answer.handoff_reason is None
    assert debug["retrieved"][0]["chunk_id"] == "FAQ-03"

def test_working_hours_answered(settings) -> None:
    answer, _ = _rag(settings).answer("What are your working hours?")
    assert answer.grounded is True
    assert "FAQ-02" in answer.used_chunk_ids
    assert "9:00" in answer.answer

def test_fixed_fee_price_list_question_is_answered(settings) -> None:
    answer, debug = _rag(settings).answer("How much does AC general service cost?")
    assert answer.grounded is True
    assert answer.used_chunk_ids == ["PRICE-LIST"]
    assert "599" in answer.answer
    assert debug["retrieved"][0]["chunk_id"] == "PRICE-LIST"

def test_repair_cost_question_is_not_answered_and_hands_off(settings) -> None:
    answer, _ = _rag(settings).answer("How much will the repair cost?")
    assert answer.grounded is False
    assert answer.used_chunk_ids == []
    assert "don't have that information" in answer.answer
    assert answer.handoff_reason and "repair cost" in answer.handoff_reason

def test_out_of_scope_question_is_refused(settings) -> None:
    answer, _ = _rag(settings).answer("Do you repair Samsung TVs?")
    assert answer.grounded is False
    assert answer.handoff_reason

def test_repair_cost_guard() -> None:
    assert looks_like_repair_cost_question("How much will the repair cost?") is True
    assert looks_like_repair_cost_question("How much does AC general service cost?") is False
    assert looks_like_repair_cost_question("Do you charge a visiting fee?") is False

def test_retriever_is_a_langchain_retriever_returning_documents(settings) -> None:
    rag = _rag(settings)
    assert isinstance(rag.retriever, BaseRetriever)
    docs = rag.retriever.invoke("Do you carry spare parts?")
    assert len(docs) == 3
    assert all(isinstance(d, Document) for d in docs)
    assert {"chunk_id", "title", "kind", "score"} <= set(docs[0].metadata)
    assert docs[0].metadata["chunk_id"] == "FAQ-05"
    assert rag.chunks[0].chunk_id.startswith("FAQ-")
