from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fixflow.agents.prompts import CALL_MENU_PROMPT, DETAIL_PROMPT
from fixflow.config import Settings
from fixflow.llm import StructuredChain, build_chat_model
from fixflow.nlu import analyze_detail_message, classify_call_voice
from fixflow.rag import RAGService
from fixflow.schemas import CallResponseAnalysis, DetailTurnAnalysis

def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    settings = Settings.from_env()
    settings.configure_tracing()
    real = settings.use_real_llm
    print(f"LLM_PROVIDER={settings.llm_provider}  use_real_llm={real}  model={settings.openai_model}")
    print(f"OPENAI_API_KEY={'set' if settings.openai_api_key else 'not set'}  "
          f"LANGSMITH_TRACING={'on' if settings.langsmith_tracing and settings.langsmith_api_key else 'off'}")
    if settings.llm_provider.lower() == "openai" and not settings.openai_api_key:
        print("ERROR: LLM_PROVIDER=openai but OPENAI_API_KEY is empty -> the app will silently use the mock fallback.")
        return 1

    model = build_chat_model(settings)
    if model is not None:
        try:
            reply = model.invoke("Reply with the single word OK.")
            print(f"OpenAI connectivity: OK -> {str(reply.content)[:60]!r}")
        except Exception as exc:
            print(f"OpenAI connectivity: FAILED -> {type(exc).__name__}: {exc}")
            return 1

    failures = 0

    call_chain = StructuredChain(
        name="calling_agent.menu_intent", prompt=CALL_MENU_PROMPT, schema=CallResponseAnalysis,
        mock_fn=lambda v: classify_call_voice(v["customer_text"]), settings=settings, model=model,
    )
    res, meta = call_chain.invoke({
        "visit_summary": "V08 | Karan Mehta | tomorrow | water heater | leaking",
        "channel": "voice", "customer_text": "Do not call me again.",
    })
    print(f"\n[1] calling_agent.voice_intent -> provider={meta['provider']} fallback={meta['fallback_used']} "
          f"error={meta['error']}\n    intent={res.intent} confidence={res.confidence}")
    failures += int(real and meta["fallback_used"])

    detail_chain = StructuredChain(
        name="detail_agent.extract", prompt=DETAIL_PROMPT, schema=DetailTurnAnalysis,
        mock_fn=lambda v: analyze_detail_message(v["customer_text"], v["expected_field"]),
        settings=settings, model=model,
    )
    known = {"appliance": None, "problem": None, "landmark": None, "preferred_slot": None, "slot_confidence": "none"}
    text = "फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11"
    res, meta = detail_chain.invoke({
        "customer_text": text, "expected_field": "problem", "known_json": json.dumps(known, ensure_ascii=False),
    })
    print(f"\n[2] detail_agent.extract (Hindi) -> provider={meta['provider']} fallback={meta['fallback_used']} "
          f"error={meta['error']}\n    " + json.dumps(res.model_dump(exclude_none=True), ensure_ascii=False))
    failures += int(real and meta["fallback_used"])

    rag = RAGService(settings.faq_path, settings)
    for question in ("Do you charge a visiting fee?", "How much will the repair cost?"):
        answer, debug = rag.answer(question)
        print(f"\n[3] rag_agent.answer ({question}) -> provider={debug['provider']} fallback={debug['fallback_used']} "
              f"error={debug['error']}\n    grounded={answer.grounded} used={answer.used_chunk_ids}\n    {answer.answer}")
        failures += int(real and debug["fallback_used"])

    if real and failures:
        print(f"\nRESULT: real LLM mode was requested but {failures} step(s) fell back to deterministic rules - check the error above.")
        return 1
    print("\nRESULT: OK — " + ("real LLM mode answered every step." if real else "mock mode (no API key needed)."))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
