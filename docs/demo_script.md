# Demo Script (3 minutes)

Record the terminal at ~120% (or cut gaps), with the browser on LangSmith optional and `docs/flow_diagram.png` + `docs/test_results.md` in tabs.

## Before recording

```powershell
# from D:\FixFlow, with Docker Desktop running
docker compose up -d
python -m fixflow.cli init-db
python -m fixflow.cli demo > "$env:TEMP\demo_run.txt"
```

The deterministic demo works in mock mode without any API key. To show live OpenAI answers, set `LLM_PROVIDER=openai` + `OPENAI_API_KEY` in `.env` and run `python -m fixflow.cli run --no-transcripts` (wording varies, schedule outcomes are the same). For LangSmith cloud traces set `LANGSMITH_TRACING=true` + `LANGSMITH_API_KEY` in `.env` and run `python scripts/capture_traces.py` before recording.

## Shot list

| Time | Screen / command | Narration |
| --- | --- | --- |
| 0:00–0:20 | Show `docs/flow_diagram.png` | "FixFlow is a LangGraph voice agent for an appliance repair service. It calls tomorrow's 10 customers in English, Hindi or Hinglish, confirms or reschedules visits, extracts details as JSON, answers questions with RAG, and a decision agent builds tomorrow's schedule for 3 technicians while filling freed slots from a 4-customer waiting list. Unclear or urgent cases go to a human." |
| 0:20–0:40 | `docker compose up -d`, `python -m fixflow.cli init-db` | "PostgreSQL and MongoDB run in Docker. Seeding gives 3 technicians, 10 booked visits across 12 slots and 4 waiting-list customers. Postgres holds operational state; Mongo holds transcripts, extracted JSON and decision logs." |
| 0:40–1:25 | `python -m fixflow.cli run --no-transcripts` | "Now the graph runs all 10 calls. Case 1 presses 7 twice: re-prompted, then callback. Case 2 never answers: three attempts saved. Case 3 confirms and then says she won't be home: cancelled after confirmation, slot released. Case 4 says 'after lunch, maybe': one clarification, still unclear, sent to a human with the slot held. Case 5 wants 9 to 11 which is full: the agent offers 2 to 4 PM, the customer accepts, and the decision agent moves her to T2 2–4 PM. Case 6 reports a burning smell: safety script and urgent escalation. Case 7 asks the repair cost: RAG says it doesn't know and hands off. Case 8 says do not call: DNC flag, cancellation, slot released. Cases 9 and 10 are happy paths in Hindi and English." |
| 1:25–1:50 | Scroll to "FINAL SCHEDULE BY TECHNICIAN", "WAITING LIST → SCHEDULE", "HUMAN TASK QUEUE" | "All 12 technician slots are filled: cancellations freed slots and Farah, Rohit, Meera and Abdul from the waiting list were promoted by priority and slot preference. Six cases are in the human queue with a one-line reason each." |
| 1:50–2:15 | `python -m fixflow.cli schedule`, `python -m fixflow.cli human-cases`, `python -m fixflow.cli constraint` | "This is the SQL query listing tomorrow's schedule by technician. This MongoDB query returns only cases sent to a human. And PostgreSQL blocks a duplicate booking of T1 at 9–11 with `uq_final_schedule_technician_slot`." |
| 2:15–2:35 | `python -m fixflow.cli ask "Do you charge a visiting fee?"` then `ask "How much will the repair cost?"` | "RAG answers from the FAQ — a ₹299 visiting fee. When the answer isn't in the knowledge base, it says so and hands off instead of guessing." |
| 2:35–2:50 | LangSmith project `fixflow-voice-agent`: open `successful-call-C10-confirmed` and `failed-call-C01-wrong-key` (or the JSON files in `artifacts/traces/` if offline) | "LangSmith traces every node. The successful trace shows the call confirmed with complete structured details. The failed trace shows the wrong-key path: re-prompt, callback, human hand-off." |
| 2:50–3:00 | `python -m pytest -q` → 66 passed; show `docs/test_results.md` | "66 automated tests cover NLU, RAG, database constraints and every scenario end to end. Results and design docs are in the repo." |

## Optional 40-second interactive add-on

```powershell
python -m fixflow.cli init-db
python -m fixflow.cli run-case 10 --interactive
# type: 1
# type: My fridge is not cooling, near the temple in Green Park, and 2 to 4 PM works.
```

## What the demo should cover

- [ ] All 8 edge-case scenarios (the decision list at 0:40–1:25 is enough)
- [ ] Final schedule and at least one SQL / MongoDB query output
- [ ] Duplicate-slot constraint failing
- [ ] Both traces (successful + failed) on LangSmith or locally
- [ ] One sentence on PostgreSQL vs MongoDB
