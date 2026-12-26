# Design Notes

## Overview

FixFlow is a voice-agent backend for a fictional home-appliance repair service (FixFlow HomeCare). The day before a booked repair visit it calls the customer, confirms or changes the visit, collects the appliance problem, address landmark and preferred time slot, answers questions from an FAQ + price list, and builds tomorrow's technician schedule. Anything unclear, urgent or not answerable from the knowledge base goes to a human with a one-line reason.

Everything runs locally: PostgreSQL and MongoDB in Docker, LangGraph for orchestration, LangChain for prompts/structured output/retrieval. A deterministic mock LLM mode makes tests and demos reproducible without any API key; setting `LLM_PROVIDER=openai` + `OPENAI_API_KEY` switches the same chains to a real OpenAI model.

## Component map

| Area | Files |
| --- | --- |
| Graph topology, routing, persistence node | `fixflow/graph.py` |
| Calling agent | `fixflow/agents/calling.py`, prompts and templates in `fixflow/agents/prompts.py`, `fixflow/messages.py` |
| Detail agent | `fixflow/agents/detail.py` |
| RAG node and human hand-off node | `fixflow/agents/knowledge.py`, `fixflow/rag.py` |
| Decision agent | `fixflow/agents/decision.py` |
| Deterministic NLU (mock LLM and fallback) | `fixflow/nlu.py` |
| Prompts and structured-output wrapper | `fixflow/agents/prompts.py`, `fixflow/llm.py`, `fixflow/schemas.py` |
| PostgreSQL | `fixflow/db/schema.sql`, `fixflow/db/seed_data.py`, `fixflow/db/postgres.py` |
| MongoDB | `fixflow/db/mongo.py` |
| CLI and runners | `fixflow/cli.py`, `fixflow/runner.py`, `fixflow/config.py`, `fixflow/context.py`, `fixflow/domain.py` |
| Tracing | `fixflow/tracing.py`, `scripts/capture_traces.py` |
| Scenarios and knowledge base | `data/scenarios.json`, `data/faq_price_list.md`, `data/fine_tuning_samples.jsonl` |

## Graph and state

`GraphState` holds `run_id`, `run_name`, `queue` (visit ids left), `current` (per-visit working memory), `scripts` (scripted customer inputs), `interactive`, `allocate_waitlist`, `outcomes` and `trace_events` (append reducers), `decision_summary`.

Nodes: `load_next_visit`, `calling_agent`, `detail_agent`, `rag_agent`, `human_handoff`, `finalize_visit`, `decision_agent`.

Routing uses conditional edges that read `current["next_route"]`, plus `_route_after_load` (skip the call when the customer is already flagged `do_not_call`) and `_route_after_finalize` (loop to the next visit or run `decision_agent`). The calling node has a self-loop for wrong keys / no answers while retries remain. RAG can resume either the calling node or the detail node depending on where the question was asked. The graph is compiled with LangGraph's `MemorySaver` checkpointer under a unique `thread_id` per run.

## Detail collection

The detail agent asks for problem, landmark and preferred slot, calling the LangChain extraction chain on every customer message.

- **All-in-one replies** (e.g. a single Hindi sentence with problem, landmark and slot) are merged and finish in one turn.
- **Vague time** ("sometime after lunch, maybe") gets one clarification question with the afternoon options. If the second reply is still vague, the visit is marked `pending_human` with the raw quote and the original slot stays held.
- **Preferred slot already full**: availability is checked against `final_schedule` (3 active technicians per slot). If full, the agent offers the earliest open slot other than the requested and current slot; acceptance sets the new preferred slot and marks `alternate_accepted`, decline goes to a human hand-off with a slot-unavailable reason.
- **Cancellation after confirmation**, **do-not-call** and **urgent safety reports** (burning smell, smoke, sparks) short-circuit collection: cancellation releases the slot; DNC sets `customers.do_not_call = true`; urgent reports read a safety script and route straight to human hand-off with urgent priority.
- **Questions** are merged for any details already present, then routed to RAG. A grounded answer resumes collection; an ungrounded one goes to `human_handoff`.

## Decision engine

`decision_agent` runs once after all calls in one PostgreSQL transaction:

- **A. Release** — active rows of `cancelled`, `do_not_call` and `rescheduled` visits are marked `cancelled` (kept as history).
- **B. Assign reschedules** — for each accepted target slot, prefer the same technician if free, else the lowest-id free technician. If the target was taken between call time and schedule build, the original slot is restored (if free), the visit becomes `pending_human` and a human task is created.
- **C. Update kept visits** — schedule status becomes `confirmed`, `unconfirmed`, `pending_human` or `urgent`.
- **D. Waiting list** — waiting customers are processed by `priority ASC, requested_at ASC`: non-flexible customers get their preferred slot if a technician is free, flexible customers get the earliest open slot. A new visit (`V11`–`V14` in the mock data) is created per promotion, and each insert runs inside a savepoint so a race (`UniqueViolation`) skips that customer instead of aborting the batch. Unplaced customers get a human task.
- **E. Human tasks + logs** — `human_tasks` rows and `decision_logs` documents (action, technician, slot, human flag, priority, one-line reason) are written for every outcome.

Scheduling is deterministic on purpose: it is auditable, reproducible and cheap to test, while wording and free-text extraction benefit from the LLM in the conversation agents.

## Data model

**PostgreSQL (operational truth):** `customers`, `visits`, `technicians`, `waiting_list`, `call_responses`, `final_schedule`, `human_tasks`. These are relational, concurrently updated and need transactions and constraints.

**Hard guarantees:**

- `uq_final_schedule_technician_slot ON final_schedule(technician_id, visit_date, slot) WHERE status <> 'cancelled'`
- `uq_final_schedule_active_visit ON final_schedule(visit_id) WHERE status <> 'cancelled'`

Cancelled rows are exempt so a freed slot can be re-booked without losing history. `final_schedule` is seeded with the 10 existing bookings and updated into the final schedule by the decision agent.

**MongoDB (documents and audit):** `call_transcripts` (turns, final outcome, RAG queries), `extracted_details` (extracted JSON, per-turn analyses, RAG queries), `decision_logs` (one document per decision), `agent_runs` (run summary, counts, trace id). These are write-once, variable-shaped documents read for audit/analytics and never used for slot locking.

`call_responses` stores every menu outcome (DTMF key, voice text, no-answer) and every detail turn, with the agent reply, language and trace id.

## RAG

- Knowledge base `data/faq_price_list.md`: 11 FAQ entries + one price-list table with six fixed-fee services.
- LangChain `MarkdownHeaderTextSplitter` splits it into 12 chunks; `TfidfRetriever(BaseRetriever)` over word TF-IDF (1–2 grams) + char n-grams (3–5) returns the top 3 `Document`s with scores. Runs fully offline.
- Mock answerer: uses an FAQ chunk when at least 60% of its title content words appear in the question; price questions need a price word plus a listed service. Real-LLM mode receives the same retrieved context with strict "grounded=false if not directly answered" instructions.
- `looks_like_repair_cost_question()` guards both modes: final repair cost is deliberately absent from the knowledge base, so "How much will the repair cost?" always returns `grounded=false` and goes to a human.

## LLM modes

| `.env` | Behaviour |
| --- | --- |
| `LLM_PROVIDER=mock` (default) | Deterministic rules in `fixflow/nlu.py` and `fixflow/rag.py` stand in for the model. Same prompts and Pydantic output. |
| `LLM_PROVIDER=openai` + `OPENAI_API_KEY` | `StructuredChain` runs `prompt \| ChatOpenAI(model).with_structured_output(Schema)`. Errors or invalid output fall back to the rules and are recorded on the trace event. |

Verified with `gpt-4o-mini`: `python scripts/check_llm.py` reported `provider=langchain-openai fallback=False` for every step, and a full live batch produced the expected outcome for all 10 scripted visits (12 active schedule rows, 4 wait-list promotions, 6 human tasks, zero fallback events). Live replies vary in wording and in free-text fields such as `problem`/`landmark`.

`python -m pytest -q` always runs in mock mode (`tests/conftest.py` overrides env unless `FIXFLOW_TEST_PROVIDER=openai`), because the suite asserts exact deterministic outcomes. `scripts/capture_traces.py` and `scripts/generate_reports.py` also force mock mode so generated artefacts stay reproducible. `scripts/check_llm.py` and `python -m fixflow.cli run` use the real key when configured.

## Tracing

`Settings.configure_tracing()` sets `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` and the legacy `LANGCHAIN_*` variables before the graph runs. LangGraph/LangChain then upload every node run and model call to LangSmith (project `fixflow-voice-agent`). `scripts/capture_traces.py` runs `successful-call-C10-confirmed`, `failed-call-C01-wrong-key` and `batch-run` from fresh databases in deterministic mock mode so their traces match `docs/test_results.md`. Every CLI run is traced as well under its run name. Each node also appends lightweight step events to `GraphState.trace_events`; the tests assert on those events without calling LangSmith.

## Scenario results

The 10 scripted calls in `data/scenarios.json`:

| # | Customer | Result |
| --- | --- | --- |
| 1 | Presses 7 | Re-prompt, then callback; unconfirmed/wrong_key; high callback task |
| 2 | No answer | 3 attempts saved; unconfirmed/no_answer; high callback task |
| 3 | 1, then "I will not be home" | Cancelled after confirmation; slot released |
| 4 | "after lunch, maybe" | One clarification, still vague; pending_human; held slot |
| 5 | Wants a full slot | Offered 14:00–16:00, accepted; moved T2 16–18 → T2 14–16 |
| 6 | Burning smell | Safety script, urgent escalation, technician flagged URGENT |
| 7 | "How much will the repair cost?" | RAG refuses, human hand-off for callback |
| 8 | "Do not call me again" | DNC flag, visit cancelled, slot released, compliance task |
| 9 | Hindi all-in-one | Confirmed; structured JSON saved with language `hi` |
| 10 | English all-in-one | Confirmed; structured JSON saved |

Full transcripts and database evidence: `docs/test_results.md`.

## Limitations and next steps

- Mock mode uses pattern rules; unrecognised phrasings safely fall through to clarification or human hand-off instead of guessing.
- The decision agent does not optimise travel time or skills beyond keeping the same technician first; it treats all active technicians as interchangeable per slot.
- Calling is simulated (scripted inputs or `--interactive` typing). Real telephony (Twilio/Exotel) would plug in via the APIs/webhooks shown in `docs/integration_design.png`.
- Traces live in LangSmith; a `LANGSMITH_API_KEY` and `LANGSMITH_TRACING=true` are required to upload them.
- Possible next steps: route technicians by skill/area, add a real telephony adapter, swap TF-IDF for embedding retrieval, and learn reply phrasing from the JSONL samples.
