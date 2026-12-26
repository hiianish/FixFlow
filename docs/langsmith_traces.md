# LangSmith Tracing

FixFlow sends every graph run to **LangSmith** (project `fixflow-voice-agent` by default). This page covers how tracing is wired, how to capture the two main traces (one successful call, one failed call), and what to look for in the UI.

## How tracing is wired

| Layer | Mechanism |
| --- | --- |
| Graph run | `Settings.configure_tracing()` sets `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` (and the legacy `LANGCHAIN_TRACING_V2` / `LANGCHAIN_API_KEY` / `LANGCHAIN_PROJECT` names) before the graph is built. Each `graph.invoke(...)` passes `run_name`, `tags` and `metadata` (`run_id`, `visit_ids`). |
| Node / model spans | LangGraph/LangChain auto-tracing turns every node (`calling_agent`, `detail_agent`, `rag_agent`, `human_handoff`, `finalize_visit`, `decision_agent`) into a child run, and real `ChatOpenAI` calls appear as LLM runs with the rendered prompt and structured output underneath. |
| Run metadata in databases | `agent_runs` (MongoDB) stores a summary per run (`run_id`, `run_name`, outcome statuses, counts, `langsmith_project`, `langsmith_tracing`, `trace_event_count`). `call_responses.trace_id` and `decision_logs.trace_id` hold the run id so any call/decision can be matched to its trace. |
| Per-step events | Each node also returns lightweight events (`node`, `step`, `inputs`, `outputs`, `prompt`, `provider`, `duration_ms`, `status`, `error`) into `GraphState.trace_events`; tests assert on these without calling LangSmith. |

Environment (`.env`):

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_...
LANGSMITH_PROJECT=fixflow-voice-agent
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

Use a key that can write traces (a tracing-only key is enough to upload; the LangSmith UI is used to read/share runs).

## Capture the two main traces

```powershell
python scripts/capture_traces.py
```

The script starts each run from a freshly seeded database, forces `LLM_PROVIDER=mock` so the runs are deterministic and match `docs/test_results.md`, and leaves the databases in the full-batch demo state:

| Step | Run name (suffix = 8-char run id) | Tags | Expected result |
| --- | --- | --- | --- |
| 1 | `successful-call-C10-confirmed-xxxxxxxx` | `outcome:success`, `case:10`, `language:en` | Emily D'Souza (V10) presses 1, gives problem + landmark + slot in one English sentence; visit confirmed and kept with T3 09:00–11:00. |
| 2 | `failed-call-C01-wrong-key-xxxxxxxx` | `outcome:failed`, `case:1`, `handoff:unconfirmed_callback` | Ramesh Iyer (V01) presses 7 twice; the invalid key is re-prompted once, then the call ends with a callback promise: visit unconfirmed, slot held, high-priority human task. |
| 3 | `batch-run-xxxxxxxx` | `batch` | All 10 customers, 4 wait-list promotions, 12/12 slots filled, 6 human hand-offs. |

Open https://smith.langchain.com → project **fixflow-voice-agent** → filter/search by run name or tag. Each run has a **Share** button in the UI; copy those links here if you want them in the repo:

| Trace | LangSmith share URL |
| --- | --- |
| Successful trace | _(paste share link)_ |
| Failed trace | _(paste share link)_ |
| Batch run | _(paste share link)_ |

Any other run is traced too: interactive `run-case` / `run` runs appear under their run names (e.g. `case_05_full_slot`, `live-demo-check`), with live-model traces showing `langchain-openai` generations.

## Trace 1 — successful call

Flow: `load_next_visit → calling_agent → detail_agent → finalize_visit → decision_agent` (6 node events).

| # | Node / step | What the trace shows |
| --- | --- | --- |
| 1 | `load_next_visit / load_visit` | V10, Emily D'Souza, existing booking T3 09:00–11:00, `do_not_call=false`. |
| 2 | `calling_agent / menu_dtmf` | Keypad `1` → confirm; agent reply "Thank you! Your visit for tomorrow is confirmed…"; next route `detail_agent`. |
| 3 | `detail_agent / extract_turn` | Structured JSON: `appliance=washing_machine`, `problem=not spinning`, `landmark=Near the bus depot in Andheri West`, `preferred_slot=09:00-11:00`, `slot_confidence=exact`, `language=en` (with the extraction prompt underneath). |
| 4 | `finalize_visit / persist_visit` | Postgres `visits` + `call_responses` updated; Mongo `call_transcripts` + `extracted_details` inserted; 2 call responses, 6 transcript turns. |
| 5 | `decision_agent / decision` | `keep_confirmed`, T3 09:00–11:00, `human_handoff=false`, one-line reason. |
| 6 | `decision_agent / schedule_built` | Counts: 10 active schedule rows (single-visit run), 0 human tasks, 0 wait-list changes. |

## Trace 2 — failed call

"Failed" means the call objective was not achieved (the customer could not confirm); the graph recovers through conditional routing and a human hand-off instead of crashing.

| # | Node / step | What the trace shows |
| --- | --- | --- |
| 1 | `load_next_visit / load_visit` | V01, Ramesh Iyer, existing booking T1 09:00–11:00. |
| 2 | `calling_agent / menu_dtmf` | Keypad `7` → `wrong_key`; agent re-prompts "Please press 1… 2… 3…"; self-loop back to `calling_agent`. |
| 3 | `calling_agent / menu_dtmf` | Second `7` → `wrong_key`; `next_route=human_handoff`; agent says a colleague will call back. |
| 4 | `human_handoff / handoff` | `kind=unconfirmed_callback`, `priority=high`, reason: invalid menu response twice, visit unconfirmed, slot T1 9:00–11:00 held until 8:00 PM. |
| 5 | `finalize_visit / persist_visit` | Both wrong key presses saved in `call_responses`; visit `unconfirmed`; transcript + extraction saved in Mongo. |
| 6 | `decision_agent / decision` | `hold_and_escalate`, T1 09:00–11:00, `human_handoff=true`, one-line reason. |
| 7 | `decision_agent / schedule_built` | 1 human task created, schedule row kept with status `unconfirmed`. |

## Filtering and troubleshooting

- Filter by tag `outcome:success` or `outcome:failed`, or by name prefix `successful-call-` / `failed-call-`.
- In a trace, expand `detail_agent` / `rag_agent` / `menu_voice` runs to see the rendered prompt and the parsed Pydantic output; `provider=langchain-openai` means the real model answered, while a fallback step shows the rule-based provider and the recorded error.
- If nothing appears in LangSmith, check that `.env` has `LANGSMITH_TRACING=true` and a non-empty `LANGSMITH_API_KEY`, and that the process was started after editing `.env` (`Settings.from_env()` reads it at startup). The CLI prints `LangSmith: run '<name>' sent to project '<project>'` when tracing is enabled.
