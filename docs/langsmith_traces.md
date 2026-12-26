# LangSmith Traces

FixFlow writes **two main LangSmith traces: one successful call and one failed call**, plus a local run tree for every run. This page explains how tracing is wired, what the captured traces contain, and how to publish the cloud links when a LangSmith API key is available.

## How tracing is wired

| Layer | Mechanism |
| --- | --- |
| Graph run | LangGraph/LangChain auto-tracing. `Settings.configure_tracing()` sets `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` (and the legacy `LANGCHAIN_TRACING_V2` / `LANGCHAIN_API_KEY` / `LANGCHAIN_PROJECT` names) before the graph is invoked. Each `graph.invoke(...)` passes `run_name`, `tags` and `metadata` (run_id, visit_ids). |
| Node / model spans | Every node (`calling_agent`, `detail_agent`, `rag_agent`, `human_handoff`, `finalize_visit`, `decision_agent`) becomes a child run in LangSmith; real `ChatOpenAI` calls (when `LLM_PROVIDER=openai`) appear as LLM runs underneath. |
| Local mirror (always on) | Each node step appends a trace event (`node`, `step`, `inputs`, `outputs`, `prompt`, `provider`, `duration_ms`, `status`, `error`). At the end of a run the events are written to `artifacts/traces/<run_name>.json` as a LangSmith-style run tree (`id`, `name`, `tags`, `inputs`, `outputs`, `child_runs`, `events`). This works with **no API key** and is what the tests inspect. |
| Mongo | `agent_runs` stores a run summary (trace id, counts, local trace path). `call_responses.trace_id` and `decision_logs.trace_id` hold the LangSmith run id. |

Environment (`.env`):

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_...        # https://smith.langchain.com -> Settings -> API Keys
LANGSMITH_PROJECT=fixflow-voice-agent
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

## Publish / refresh the two traces

```bash
python scripts/capture_traces.py
```

What it does (each run starts from a freshly seeded database so it is isolated). It forces `LLM_PROVIDER=mock` so the traces are deterministic and match `docs/test_results.md`; LangSmith upload is still controlled by `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` in `.env`:

| Step | Run name | Tags | Expected result |
| --- | --- | --- | --- |
| 1 | `successful-call-C10-confirmed` | `outcome:success`, `case:10`, `language:en` | Emily D'Souza (V10) presses 1, gives problem + landmark + slot in one English sentence, visit is confirmed and kept with T3 09:00–11:00. |
| 2 | `failed-call-C01-wrong-key` | `outcome:failed`, `case:1`, `handoff:unconfirmed_callback` | Ramesh Iyer (V01) presses 7 twice, invalid key is re-prompted once, then the call ends with a callback promise: visit unconfirmed, slot held, high-priority human task. |
| 3 | `batch-run` | `batch` | All 10 customers, 4 wait-list promotions, 12/12 slots filled, 6 human hand-offs; leaves the databases in the documented demo state. |

`artifacts/traces/trace_manifest.json` records the run ids, file paths and outcomes of the latest capture.

> **Note on this repository:** the local traces were captured with `LLM_PROVIDER=mock` and **cloud tracing disabled** because no LangSmith API key was set in `.env`. The local trace files below are complete and mirror the LangSmith run tree; add your key (`LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY=lsv2_...`), re-run `python scripts/capture_traces.py`, open the project in LangSmith and paste the two share URLs into the table. To trace **live** OpenAI calls instead, set `LLM_PROVIDER=openai` + `OPENAI_API_KEY` and run e.g. `python -m fixflow.cli run-case 10 --run-name live-success` (the trace then shows `provider: langchain-openai` events).

## Share links (fill after running with your key)

| Trace | LangSmith share URL |
| --- | --- |
| Successful trace — `successful-call-C10-confirmed` | _(paste link here)_ |
| Failed trace — `failed-call-C01-wrong-key` | _(paste link here)_ |
| Full batch (optional) — `batch-run` | _(paste link here)_ |

Local files included in this repo:

| Trace | File | Events |
| --- | --- | --- |
| Successful | [`artifacts/traces/successful-call-C10-confirmed.json`](../artifacts/traces/successful-call-C10-confirmed.json) | 6 |
| Failed | [`artifacts/traces/failed-call-C01-wrong-key.json`](../artifacts/traces/failed-call-C01-wrong-key.json) | 7 |
| Full batch | [`artifacts/traces/batch-run.json`](../artifacts/traces/batch-run.json) | 67 |
| Manifest | [`artifacts/traces/trace_manifest.json`](../artifacts/traces/trace_manifest.json) | — |

## Trace 1 — successful call (`successful-call-C10-confirmed`)

Flow: `load_next_visit → calling_agent → detail_agent → finalize_visit → decision_agent`.

| # | Node / step | What the trace shows |
| --- | --- | --- |
| 1 | `load_next_visit / load_visit` | V10, Emily D'Souza, existing booking T3 09:00–11:00, `do_not_call=false`. |
| 2 | `calling_agent / menu_dtmf` | Keypad `1` → `confirm`; agent reply "Thank you! Your visit for tomorrow is confirmed…"; next route `detail_agent`. |
| 3 | `detail_agent / extract_turn` | Provider `deterministic-mock`; **prompt** is the rendered LangChain extraction prompt (known fields, asked field, valid slots); **output** is the structured JSON: `appliance=washing_machine`, `problem=not spinning`, `landmark=Near the bus depot in Andheri West`, `preferred_slot=09:00-11:00`, `slot_confidence=exact`, `language=en`. |
| 4 | `finalize_visit / persist_visit` | Postgres `visits` + `call_responses` updated; Mongo `call_transcripts` + `extracted_details` inserted; 2 call responses, 6 transcript turns. |
| 5 | `decision_agent / decision` | `keep_confirmed`, T3 09:00–11:00, `human_handoff=false`, one-line reason. |
| 6 | `decision_agent / schedule_built` | Counts: 10 active schedule rows (single-visit run), 0 human tasks, 0 wait-list changes. |

Result: **success** — confirmed with complete details, no human needed.

## Trace 2 — failed call (`failed-call-C01-wrong-key`)

"Failed" here means the call objective was **not** achieved (the customer could not confirm), with the graph recovering through conditional routing and a human hand-off instead of crashing.

| # | Node / step | What the trace shows |
| --- | --- | --- |
| 1 | `load_next_visit / load_visit` | V01, Ramesh Iyer, existing booking T1 09:00–11:00. |
| 2 | `calling_agent / menu_dtmf` | Keypad `7` → `detected_intent=wrong_key`, `menu_outcome=wrong_key_retry`; agent re-prompts "Please press 1…2…3…"; self-loop back to `calling_agent`. |
| 3 | `calling_agent / menu_dtmf` | Second `7` → `wrong_key`; `next_route=human_handoff`, `human_handoff=true`; agent says a colleague will call back. |
| 4 | `human_handoff / handoff` | `kind=unconfirmed_callback`, `priority=high`, reason: invalid menu response twice, visit unconfirmed, slot T1 9:00–11:00 AM held until 8:00 PM. |
| 5 | `finalize_visit / persist_visit` | Both wrong key presses saved (`call_responses`), visit status `unconfirmed`, Mongo transcript + extraction saved. |
| 6 | `decision_agent / decision` | `hold_and_escalate`, T1 09:00–11:00, `human_handoff=true`, one-line reason. |
| 7 | `decision_agent / schedule_built` | 1 human task created, schedule row kept with status `unconfirmed`. |

Result: **failed call, handled safely** — no booking was wrongly confirmed, both invalid inputs are auditable, and a high-priority callback task exists.

## Mapping to what LangSmith shows

| Local trace JSON | LangSmith UI |
| --- | --- |
| `name`, `tags`, `extra.metadata` | Trace name, tags, metadata (filter by `outcome:success` / `outcome:failed`) |
| `child_runs[]` (grouped consecutive node events) | Collapsible run tree per node (`calling_agent`, `detail_agent`, …) |
| `events[].prompt` | Input prompt of the LLM/structured step |
| `events[].outputs` | Output (parsed Pydantic object / decision / reply) |
| `events[].provider`, `status`, `error` | Which model or fallback answered, and whether a fallback occurred |
| `outputs.outcomes[]` | Final per-visit status and one-line reason |

The same structure appears in the full batch run (`batch-run`): one `calling_agent`/`detail_agent` run per visit, a `rag_agent` run for Priya Nair's "How much will the repair cost?", six `human_handoff` runs and one `decision_agent` run covering all 10 visits + 4 wait-list promotions.
