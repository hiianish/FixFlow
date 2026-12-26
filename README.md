# FixFlow — Voice AI Agent for Appliance Repair Visits

FixFlow is a small voice-agent backend for a home-appliance repair service (**FixFlow HomeCare**, mock data). The day before a booked repair visit it calls the customer, confirms or changes the visit, collects the appliance problem, address landmark and preferred time slot in English, Hindi or Hinglish as structured JSON, answers questions from an FAQ + price list using RAG, and builds tomorrow's technician schedule — including filling freed slots from the waiting list and escalating unclear, urgent or unanswerable cases to a human.

Built with **LangGraph** (state graph, conditional routing, human hand-off), **LangChain** (prompts, structured output, retriever), **RAG**, **LangSmith tracing**, **PostgreSQL 16** and **MongoDB 7**. It runs out of the box in a deterministic mock-LLM mode (no API key needed) and switches to real OpenAI models via `.env`.

---

## Features

- **Outbound confirmation call simulation** — plays the menu *"Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule"*, handles DTMF keys and spoken replies, re-prompts wrong keys (max 2), retries no-answers (max 3), and saves **every** response including wrong keys and no-answers.
- **Detail collection with structured extraction** — asks for appliance problem, nearby landmark and preferred slot; understands English, Hindi (Devanagari) and Hinglish; returns typed JSON (`appliance`, `problem`, `landmark`, `preferred_slot`, `language`, …).
- **Smart exception handling** — cancellation after confirmation, "do not call me again", burning smell / smoke / sparks (safety script + urgent escalation), vague preferred time (one clarification, then human), requested slot already full (offers the next open slot).
- **RAG answers with refusal** — answers from a short FAQ + price list; when the answer is not there it says so and passes the question to a human. Exact repair cost is never guessed.
- **Scheduling engine** — releases cancelled / DNC slots, assigns accepted reschedules (same technician first), fills freed and open slots from the waiting list by priority + slot preference, flags at-risk visits, and writes a one-line reason for every decision.
- **PostgreSQL + MongoDB** — transactional state and a partial unique index that makes double-booking a technician slot impossible; transcripts, extracted JSON and decision logs stored as documents.


---

## Architecture

![FixFlow agent flow](docs/flow_diagram.png)

One LangGraph `StateGraph` (`fixflow/graph.py`):

```
START → load_next_visit → calling_agent → detail_agent ⇄ rag_agent
              ↑                 │               │
              │                 ▼               ▼
              └────────── finalize_visit ← human_handoff
                                │
                                ▼  (all calls done)
                          decision_agent → END
```

| Node | Responsibility | Code |
| --- | --- | --- |
| `load_next_visit` | Pops the next visit, loads visit/customer/slot from PostgreSQL; skips the call if the customer is already flagged `do_not_call`. | `fixflow/graph.py` |
| `calling_agent` | Simulated call: menu, DTMF + voice intent, retries, DNC, questions → RAG, callback hand-offs. | `fixflow/agents/calling.py` |
| `detail_agent` | Collects problem / landmark / slot, validates the requested slot against availability, handles clarification, urgent reports, reversals and DNC. | `fixflow/agents/detail.py` |
| `rag_agent` | Answers only from the FAQ + price list; refuses and hands off when not grounded. | `fixflow/rag.py`, `fixflow/agents/knowledge.py` |
| `human_handoff` | Records the hand-off payload and says the hand-off line. | `fixflow/agents/knowledge.py` |
| `finalize_visit` | Saves call responses + visit row in PostgreSQL and transcript + extracted JSON in MongoDB. | `fixflow/graph.py` |
| `decision_agent` | Runs once after all calls: schedule build, waiting-list promotions, human tasks, one-line decision logs. | `fixflow/agents/decision.py` |

`GraphState` carries `queue`, `current` (per-visit working memory: transcript, fields, RAG queries, call responses, outcome, hand-off, `next_route`), `scripts`, `interactive`, `allocate_waitlist`, `outcomes`, `trace_events`, `decision_summary`. Conditional edges read `current["next_route"]`; `_route_after_load` skips the call for pre-existing DNC customers; `_route_after_finalize` loops back while visits remain. The graph is compiled with LangGraph's `MemorySaver` checkpointer.

---

## Quick start

Requires **Python 3.11** and Docker (Desktop or Engine + Compose). Tested on Windows PowerShell; Linux/macOS commands are equivalent.

```powershell
docker compose up -d

python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env

python -m fixflow.cli demo
```

`demo` resets both databases, runs all 10 calls through the graph, prints transcripts + decisions, the final schedule by technician, waiting-list promotions, the human task queue, RAG checks, the duplicate-slot constraint demo and the MongoDB human-handoff query.

Host ports are **5433** (PostgreSQL, database/user/password `fixflow`) and **27018** (MongoDB, database `fixflow`) so they do not clash with local installs. Override via `POSTGRES_DSN` / `MONGO_URI` in `.env` if needed.

### CLI

| Command | What it does |
| --- | --- |
| `python -m fixflow.cli init-db` | Recreate the PostgreSQL schema, seed mock data for tomorrow, reset MongoDB |
| `python -m fixflow.cli run` | Run the 10-customer batch on the current DB |
| `python -m fixflow.cli run --interactive` | Type the customer's keypad presses / replies yourself |
| `python -m fixflow.cli run-case 10` | Run one scenario in isolation |
| `python -m fixflow.cli run-case 10 --interactive` | Play a single call yourself |
| `python -m fixflow.cli ask "Do you charge a visiting fee?"` | Ask the RAG agent |
| `python -m fixflow.cli schedule` | Print tomorrow's schedule by technician (demo SQL query) |
| `python -m fixflow.cli human-cases` | MongoDB query for cases sent to a human |
| `python -m fixflow.cli constraint` | Show PostgreSQL blocking a duplicate technician-slot booking |
| `python -m fixflow.cli demo` | Full end-to-end demo |

Helper scripts: `scripts/check_llm.py` (real-key check), `scripts/capture_traces.py` (send the successful, failed and batch runs to LangSmith), `scripts/generate_reports.py` (rebuild `docs/test_results.md`), `scripts/make_diagrams.py` (regenerate the two diagram PNGs).


## Integration design

![FixFlow integration design](docs/integration_design.png)

One-page design (APIs, webhooks, database tables, failure handling, security) in [`docs/integration_design.png`](docs/integration_design.png). In short: the booking platform stays the source of truth; the agent service exposes campaign/run/schedule/human-task APIs, receives telephony webhooks (`voice`, `speech`, `status`) and booking-platform webhooks, signs outbound events with HMAC + retries, and runs the schedule build as one idempotent transaction.


## Design notes

- **Holding vs releasing slots.** Cancellations, DNC requests and accepted reschedules release the old slot. Unconfirmed (wrong key / no answer), unclear, urgent and pending-question visits keep their slot on hold and are marked `unconfirmed`, `pending_human` or `urgent`.
- **Full slots.** A requested slot is accepted if the visit already holds it or fewer than 3 active technicians are booked in it. If full, the agent offers the earliest open slot other than the requested and current slot; accept → reschedule, decline → human hand-off.
- **Waiting list.** Freed + pre-existing open slots are filled in `priority ASC, requested_at ASC` order: preferred slot for non-flexible customers, earliest open slot for flexible ones.
- **Human priorities.** `urgent` (safety), `high` (unconfirmed callback), `normal` (unclear details, unknown answer, DNC compliance).
- **Simulation.** No real telephony/SMS is used; calls are simulated with scripted inputs or `--interactive` typing. All names/numbers are fictional.
- **Dates.** The campaign date is always `date.today() + 1`; run `init-db` (or `demo`) on the day of the demo.
- **Tracing.** LangSmith is the only trace store (project `fixflow-voice-agent`); no trace files are written to the repo. Keep `LANGSMITH_API_KEY` in `.env` — it is git-ignored.

