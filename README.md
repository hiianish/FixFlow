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
- **Tracing** - LangSmith traces every run (graph nodes, prompts, structured outputs, model calls, human hand-offs) when `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` are set: project `fixflow-voice-agent`, run names `successful-call-C10-confirmed`, `failed-call-C01-wrong-key`, `batch-run`.
- **Two LLM modes** — deterministic mock mode for reproducible tests/demos and real OpenAI mode with automatic rule-based fallback.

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

Helper scripts: `scripts/check_llm.py` (real-key check), `scripts/capture_traces.py` (send the successful, failed and batch runs to LangSmith), `scripts/generate_reports.py` (rebuild `docs/test_results.md` + `docs/sample_outputs/`), `scripts/make_diagrams.py` (diagram PNGs, needs `pip install -r requirements-docs.txt`), `scripts/build_finetuning_data.py` (JSONL).

### Quick demo flow

1. Show `docs/flow_diagram.png` — calling → detail/RAG → human hand-off → decision agent.
2. `python -m fixflow.cli init-db` then `python -m fixflow.cli run --no-transcripts` — walk the outcomes from "Call scenarios".
3. `python -m fixflow.cli schedule`, `human-cases`, `constraint` — final schedule, cases sent to a human, duplicate-slot protection.
4. `python -m fixflow.cli ask "Do you charge a visiting fee?"` and `ask "How much will the repair cost?"` — grounded answer vs. refusal + hand-off.
5. `python scripts/capture_traces.py` — send the three traces to LangSmith (see "LangSmith tracing").
6. `python -m pytest -q` — 66 passed.

With `LLM_PROVIDER=openai` in `.env`, `run` takes about a minute (15 real API calls, wording varies, outcomes the same); for the fast deterministic version run `$env:LLM_PROVIDER="mock"; $env:OPENAI_API_KEY=""` first.

---

## Call scenarios

Mock customer behaviour lives in `data/scenarios.json`. Full transcripts, JSON and evidence for a real run: [`docs/test_results.md`](docs/test_results.md).

| # | Customer behaviour | What the system does | Outcome → decision |
| --- | --- | --- | --- |
| 1 | Presses **7** | Re-prompts once, then offers a callback; both presses saved (`dtmf_key='7'`, `wrong_key`). | `unconfirmed / wrong_key` → `hold_and_escalate`, high callback task, slot T1 9–11 held |
| 2 | **Does not answer** | 3 attempts, each saved as `no_answer`; callback task, slot held unconfirmed. | `unconfirmed / no_answer` → `hold_and_escalate` |
| 3 | Presses **1**, then *"Actually, I will not be home"* | Detects the reversal at the first detail turn, apologises, cancels without charge. | `cancelled / cancelled_after_confirm` → `release_slot` |
| 4 | *"Come sometime after lunch, maybe"* | Vague time → one clarification question → still vague → hands off with the raw quote. | `pending_human / unclear_details` → `escalate_human`, original slot held |
| 5 | Asks for a slot that is **already full** | Pressed 3 (reschedule); 09:00–11:00 is full (3/3) → offers 14:00–16:00 → accepted. | `rescheduled` → moved T2 16–18 → T2 14–16 (same technician), old slot released |
| 6 | Reports a **burning smell** | Safety instructions, urgent human escalation, technician flagged URGENT. | `urgent_escalated / urgent` → `escalate_human`, T2 11–13 kept + URGENT |
| 7 | *"How much will the repair cost?"* | RAG finds no grounded answer → says it doesn't know → passes the question to a human. | `pending_human / question_unanswered` → `escalate_human` |
| 8 | *"Do not call me again"* | Voice classified `do_not_call` → DNC flag on customer, visit cancelled, slot released, compliance review task. | `do_not_call` → `cancel_and_dnc` |
| 9 | *"फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11"* | One message → `{refrigerator, not working properly, अंधेरी ईस्ट स्टेशन के पास, 09:00-11:00, hi}`; agent replies in Hindi. | `confirmed` → `keep_confirmed`, T2 9–11 |
| 10 | One English sentence with problem, landmark and slot | One message → `{washing_machine, not spinning, Near the bus depot in Andheri West, 09:00-11:00, en}`. | `confirmed` → `keep_confirmed`, T3 9–11 |

**Final schedule after the batch run (12/12 slots filled):**

| Slot | T1 — Suresh Yadav | T2 — Anita Rao | T3 — Joseph D'Souza |
| --- | --- | --- | --- |
| 9:00–11:00 | V01 Ramesh Iyer · `unconfirmed` | V09 Sanjay Gupta · `confirmed` | V10 Emily D'Souza · `confirmed` |
| 11:00–13:00 | V02 Sunita Sharma · `unconfirmed` | V06 Imran Shaikh · `urgent` | V07 Priya Nair · `pending_human` |
| 14:00–16:00 | V11 Farah Khan (W01) · `waitlist_scheduled` | V05 Neha Kulkarni · `rescheduled` | V12 Rohit Verma (W02) · `waitlist_scheduled` |
| 16:00–18:00 | V04 Vikram Patil · `pending_human` | V13 Meera Joshi (W03) · `waitlist_scheduled` | V14 Abdul Rahman (W04) · `waitlist_scheduled` |

**Human task queue (6):** V06 urgent safety `[urgent]`; V01, V02 unconfirmed callbacks `[high]`; V04 unclear details, V07 unknown answer, V08 DNC compliance `[normal]`.

---

## How it works

### LangGraph flow

- `calling_agent → detail_agent` on `1` (confirm) or `3` (reschedule); `→ finalize_visit` on `2` (cancel) or DNC; self-loop on wrong key / no answer while retries remain; `→ human_handoff` when retries are exhausted.
- `detail_agent → finalize_visit` when details are complete (confirmed / rescheduled) or on cancel reversal / DNC; `→ human_handoff` for urgent reports, still-vague time, or declined alternate slot.
- `detail_agent` or `calling_agent → rag_agent → back` for questions (grounded answer resumes the conversation) or `rag_agent → human_handoff` when not grounded.
- `finalize_visit → load_next_visit` while visits remain, otherwise `decision_agent → END`.

### LangChain prompts & structured output

`StructuredChain` (`fixflow/llm.py`) wraps a `ChatPromptTemplate` + Pydantic schema (in `fixflow/schemas.py`). Prompts live in `fixflow/agents/prompts.py` (`CALL_MENU_PROMPT`, `DETAIL_PROMPT`) and `fixflow/rag.py` (`RAG_PROMPT`). With `LLM_PROVIDER=openai` it runs `prompt | ChatOpenAI(model).with_structured_output(Schema)`; on timeout or invalid output it falls back to the deterministic rules and records the error in the trace.

### Decision engine

`decision_agent` runs in one PostgreSQL transaction in five phases:

- **A. Release** — rows of `cancelled`, `do_not_call` and `rescheduled` visits are marked `cancelled` (kept as history).
- **B. Assign reschedules** — for each accepted target slot, keep the same technician if free, else the lowest-id free technician; insert a new schedule row.
- **C. Update kept visits** — schedule status `confirmed`, `unconfirmed`, `pending_human` or `urgent`.
- **D. Waiting list** — waiting customers ordered by `priority ASC, requested_at ASC`: preferred slot if free for non-flexible customers, earliest open slot otherwise. Creates new visits (`V11`–`V14`); slot inserts run in savepoints so a race (`UniqueViolation`) never aborts the batch.
- **E. Human tasks + logs** — insert `human_tasks` rows and save one JSON `decision_logs` document per choice with a one-line reason.

### RAG

- Knowledge base: `data/faq_price_list.md` — 11 FAQs + a price list of 6 fixed-fee services (visiting fee ₹299, AC general service ₹599, …).
- LangChain `MarkdownHeaderTextSplitter` → 12 chunks; `TfidfRetriever(BaseRetriever)` over word TF-IDF + char n-grams returns the top 3 `Document`s (works offline).
- The mock answerer uses FAQ title coverage or a listed service + price word; real-LLM mode uses the same context with strict "answer only if grounded" instructions. `looks_like_repair_cost_question()` guards both modes — exact repair cost is deliberately not in the KB, so it always goes to a human.

```
$ python -m fixflow.cli ask "Do you charge a visiting fee?"
Grounded : True   used=['FAQ-03']
Answer   : Yes. A flat visiting fee of ₹299 applies to every visit. It is waived if you approve the service after the technician's inspection.

$ python -m fixflow.cli ask "How much will the repair cost?"
Grounded : False   used=[]
Answer   : I'm sorry, I don't have that information with me. I'll pass this question to a human colleague who will call you back with the correct details.
```

---

## Data layer

### Why PostgreSQL + MongoDB

- **PostgreSQL** holds operational truth: anything that must stay correct under concurrency and is relational — `customers`, `visits`, `technicians`, `waiting_list`, `call_responses`, `final_schedule`, `human_tasks`. Transactions, foreign keys and partial unique indexes prevent double-booking; `call_responses` is a table so every keypad press / spoken reply / no-answer is queryable.
- **MongoDB** holds documents and audit data: `call_transcripts` (conversation turns + final outcome + RAG queries), `extracted_details` (extracted JSON + per-turn analyses), `decision_logs` (action, slot, human flag, one-line reason), `agent_runs` (run summary, counts, trace id). Append-only, schema-flexible, read by people and analytics, never used for locking.

### PostgreSQL schema (`fixflow/db/schema.sql`)

| Table | Purpose |
| --- | --- |
| `technicians` | T1–T3 with skills |
| `customers` | 14 mock customers, `do_not_call` flag, preferred language |
| `visits` | 10 booked visits + wait-list conversions; status, call outcome, extracted fields, priority |
| `waiting_list` | 4 waiting customers with preferred slot, flexible flag, priority |
| `call_responses` | Every menu response (DTMF / voice / no-answer) and every detail turn with agent reply |
| `final_schedule` | Live schedule seeded with the 10 bookings, updated by the decision agent; cancelled rows kept |
| `human_tasks` | Hand-off queue: kind, priority, reason, JSONB payload |

**No double-booking:**

```sql
CREATE UNIQUE INDEX uq_final_schedule_technician_slot
    ON final_schedule (technician_id, visit_date, slot)
    WHERE status <> 'cancelled';

CREATE UNIQUE INDEX uq_final_schedule_active_visit
    ON final_schedule (visit_id)
    WHERE status <> 'cancelled';
```

`python -m fixflow.cli constraint` tries to re-book released visit V03 into T1 09:00–11:00 (held by V01) and prints `BLOCKED by PostgreSQL: duplicate key value violates unique constraint "uq_final_schedule_technician_slot"`.

**Demo SQL — tomorrow's schedule by technician** (`PostgresStore.schedule_by_technician`):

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

Output: [`docs/sample_outputs/schedule_by_technician.csv`](docs/sample_outputs/schedule_by_technician.csv) and the grouped tables in [`docs/test_results.md`](docs/test_results.md).

### MongoDB queries

Saved document — `db.extracted_details.findOne({visit_id: "V09"})` → `extracted`:

```json
{
  "appliance": "refrigerator",
  "problem": "not working properly",
  "problem_raw": "फ्रिज ठीक नहीं चल रहा है",
  "landmark": "अंधेरी ईस्ट स्टेशन के पास",
  "preferred_slot": "09:00-11:00",
  "preferred_time_raw": "फ्रिज ठीक नहीं चल रहा है, अंधेरी ईस्ट स्टेशन के पास, सुबह 9 से 11",
  "slot_confidence": "exact",
  "language": "hi",
  "missing_fields": []
}
```

Query for cases sent to a human:

```javascript
db.decision_logs.find(
  { human_handoff: true },
  { _id: 0, visit_id: 1, customer_id: 1, customer_name: 1, action: 1,
    human_priority: 1, call_outcome: 1, reason: 1 }
).sort({ priority_rank: 1, visit_id: 1 })
```

Returns 6 documents: V06 (urgent), V01, V02 (high), V04, V07, V08 (normal). Sample outputs: [`docs/sample_outputs/`](docs/sample_outputs).

---

## LLM modes and tracing

| `.env` | Behaviour |
| --- | --- |
| `LLM_PROVIDER=mock` *(default)* | Deterministic offline stand-in for the LLM (`fixflow/nlu.py` + rule-based RAG answer); same prompts and Pydantic objects; no key needed. |
| `LLM_PROVIDER=openai` + `OPENAI_API_KEY=sk-...` (+ optional `OPENAI_MODEL`, default `gpt-4o-mini`) | Real LangChain `ChatOpenAI` calls with structured output. DTMF parsing, routing, decision rules and all DB logic stay deterministic. |

**Checking with a real OpenAI key:**

```powershell
python scripts/check_llm.py
python -m fixflow.cli init-db
python -m fixflow.cli run --no-transcripts --run-name live-openai-check
```

`check_llm.py` pings OpenAI and runs each real chain; every step should print `provider=langchain-openai fallback=False` and exit 0. A full live run with `gpt-4o-mini` produced all 10 expected outcomes (12 active slots, 4 wait-list promotions, 6 human tasks, zero fallbacks). The detail agent combines the LLM's structured output with the slot parser on alternate-slot replies, so an omitted `offer_response` cannot be mis-read as a refusal.

**Tests always use mock mode** (`tests/conftest.py`) so `python -m pytest -q` passes even when `.env` contains a real key; set `FIXFLOW_TEST_PROVIDER=openai` to run them live. `scripts/capture_traces.py` and `scripts/generate_reports.py` also force mock so the generated docs/traces stay reproducible; `check_llm.py` and the CLI `run` command use the real key.

### LangSmith tracing

`Settings.configure_tracing()` sets `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` (default `fixflow-voice-agent`) and the legacy `LANGCHAIN_*` variables before the graph runs, so LangGraph/LangChain upload every node run and model call. The run id and project are also written to Mongo `agent_runs`, and `call_responses.trace_id` / `decision_logs.trace_id` let any call or decision be matched to its trace. Each node also returns lightweight step events into `GraphState.trace_events`; the tests assert on those without calling LangSmith.

```powershell
python scripts/capture_traces.py
```

Starting from freshly seeded databases (mock LLM mode, so the outcomes match `docs/test_results.md`), it sends three runs to LangSmith:

| Run name | Tags | What the trace shows |
| --- | --- | --- |
| `successful-call-C10-confirmed-xxxxxxxx` | `outcome:success`, `case:10`, `language:en` | Emily D'Souza presses 1, gives problem + landmark + slot in one English sentence → extraction JSON → visit confirmed with T3 09:00–11:00 → `keep_confirmed`. |
| `failed-call-C01-wrong-key-xxxxxxxx` | `outcome:failed`, `case:1`, `handoff:unconfirmed_callback` | Ramesh Iyer presses 7 twice → re-prompt → callback promise → `human_handoff` → `hold_and_escalate` with a high-priority callback task. |
| `batch-run-xxxxxxxx` | `batch` | All 10 customers, 4 wait-list promotions, 12/12 slots filled, 6 hand-offs; leaves the databases in the demo state. |

Open https://smith.langchain.com → project `fixflow-voice-agent`, filter by run name or tag, and expand `calling_agent` / `detail_agent` / `rag_agent` child runs to see the rendered prompt and parsed output (`provider=langchain-openai` when the real model answered, fallback status + error otherwise). Use **Share** on a run to copy its link. Every CLI run is traced as well under its run name (`live-demo-check`, `case_05_full_slot`, `case_10_happy_english`, interactive runs under the scenario id). If a run does not appear, check `LANGSMITH_TRACING=true` and a non-empty `LANGSMITH_API_KEY` in `.env`; the CLI prints `LangSmith: run '<name>' sent to project '<project>'` when tracing is on.

---

## Fine-tuning data

[`data/fine_tuning_samples.jsonl`](data/fine_tuning_samples.jsonl) — 10 chat-format examples (`system`, `user`, `assistant`) where the assistant content is the extraction JSON, covering Hindi, Hinglish and English: all-in-one replies, single fields, vague time, urgent report, do-not-call and cancellation reversal. Optional training data for the extraction step; not required at runtime. Regenerate with `python scripts/build_finetuning_data.py`; validate with `python -m pytest tests/test_finetuning.py -q`.

---

## Integration design

![FixFlow integration design](docs/integration_design.png)

One-page design (APIs, webhooks, database tables, failure handling, security) in [`docs/integration_design.png`](docs/integration_design.png). In short: the booking platform stays the source of truth; the agent service exposes campaign/run/schedule/human-task APIs, receives telephony webhooks (`voice`, `speech`, `status`) and booking-platform webhooks, signs outbound events with HMAC + retries, and runs the schedule build as one idempotent transaction.

---

## Tests

```powershell
python -m pytest -q
# 66 passed
```

| File | Coverage |
| --- | --- |
| `tests/test_nlu.py` (37) | Slot parsing (English / Hindi / Hinglish exact + vague), language detection, scenario extraction, voice intent, landmark extraction |
| `tests/test_rag.py` (7) | FAQ grounded answers, price-list answer, repair-cost refusal, out-of-scope refusal, LangChain retriever usage |
| `tests/test_graph_e2e.py` (20) | Full batch against PostgreSQL + MongoDB: all 10 scenario outcomes, 26 call responses, 12 unique filled slots, cancelled history, wait-list order, human tasks, Mongo queries, DNC flag, `UniqueViolation` on duplicate slot, per-step run events |
| `tests/test_finetuning.py` (2) | JSONL has 10 valid examples covering all languages and intents |

Generated from a real run: [`docs/test_results.md`](docs/test_results.md), [`docs/sample_outputs/`](docs/sample_outputs).

---

## Project layout

```
.
├── README.md
├── docker-compose.yml
├── requirements.txt
├── requirements-docs.txt
├── .env.example
├── pytest.ini
├── data/
│   ├── faq_price_list.md
│   ├── scenarios.json
│   └── fine_tuning_samples.jsonl
├── fixflow/
│   ├── cli.py
│   ├── config.py
│   ├── context.py
│   ├── domain.py
│   ├── schemas.py
│   ├── llm.py
│   ├── nlu.py
│   ├── messages.py
│   ├── rag.py
│   ├── graph.py
│   ├── runner.py
│   ├── tracing.py
│   ├── agents/
│   │   ├── calling.py
│   │   ├── detail.py
│   │   ├── knowledge.py
│   │   ├── decision.py
│   │   ├── prompts.py
│   │   └── common.py
│   └── db/
│       ├── schema.sql
│       ├── seed_data.py
│       ├── postgres.py
│       └── mongo.py
├── scripts/
│   ├── check_llm.py
│   ├── capture_traces.py
│   ├── generate_reports.py
│   ├── make_diagrams.py
│   └── build_finetuning_data.py
├── tests/
└── docs/
    ├── flow_diagram.png
    ├── integration_design.png
    ├── test_results.md
    └── sample_outputs/
```

---

## Design notes

- **Holding vs releasing slots.** Cancellations, DNC requests and accepted reschedules release the old slot. Unconfirmed (wrong key / no answer), unclear, urgent and pending-question visits keep their slot on hold and are marked `unconfirmed`, `pending_human` or `urgent`.
- **Full slots.** A requested slot is accepted if the visit already holds it or fewer than 3 active technicians are booked in it. If full, the agent offers the earliest open slot other than the requested and current slot; accept → reschedule, decline → human hand-off.
- **Waiting list.** Freed + pre-existing open slots are filled in `priority ASC, requested_at ASC` order: preferred slot for non-flexible customers, earliest open slot for flexible ones.
- **Human priorities.** `urgent` (safety), `high` (unconfirmed callback), `normal` (unclear details, unknown answer, DNC compliance).
- **Simulation.** No real telephony/SMS is used; calls are simulated with scripted inputs or `--interactive` typing. All names/numbers are fictional.
- **Dates.** The campaign date is always `date.today() + 1`; run `init-db` (or `demo`) on the day of the demo.
- **Tracing.** LangSmith is the only trace store (project `fixflow-voice-agent`); no trace files are written to the repo. Keep `LANGSMITH_API_KEY` in `.env` — it is git-ignored.

---

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `PostgreSQL/MongoDB not reachable` | Start Docker Desktop, `docker compose up -d`; check ports 5433 / 27018 and `.env`. |
| Port already in use | Change host ports in `docker-compose.yml` and `DSN` / `MONGO_URI` in `.env`. |
| Missing tables or stale results | `python -m fixflow.cli init-db` then rerun. |
| Devanagari shows as `?` | Use Windows Terminal or set `$env:PYTHONUTF8="1"`; files are always UTF-8. |
| Interactive mode exits immediately | Run in a real terminal; type `1`, then the details sentence. |
| Graph/DB tests skipped | Start PostgreSQL + MongoDB and rerun `python -m pytest -q`. |
