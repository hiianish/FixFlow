from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DOCS.mkdir(parents=True, exist_ok=True)

BLUE = "#1f4e79"
LIGHT_BLUE = "#e8f1fb"
PURPLE = "#6a3d9a"
LIGHT_PURPLE = "#f1e9fa"
RED = "#b22222"
LIGHT_RED = "#fdecec"
ORANGE = "#c46a00"
LIGHT_ORANGE = "#fff4e0"
GREEN = "#1e6b3a"
LIGHT_GREEN = "#e9f6ee"
GREY = "#444444"
LIGHT_GREY = "#f0f0f0"
TEAL = "#0f6b73"
LIGHT_TEAL = "#e4f4f5"

def box(ax, x, y, w, h, title, subtitle=None, fc=LIGHT_BLUE, ec=BLUE, title_size=11.5, sub_size=8.0, title_color="#12314f"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.25,rounding_size=1.0",
                                fc=fc, ec=ec, lw=1.7, zorder=3))
    if subtitle:
        ax.text(x, y + h * 0.17, title, ha="center", va="center", fontsize=title_size, fontweight="bold", color=title_color, zorder=4)
        ax.text(x, y - h * 0.20, subtitle, ha="center", va="center", fontsize=sub_size, color="#2b3a46", zorder=4, linespacing=1.25)
    else:
        ax.text(x, y, title, ha="center", va="center", fontsize=title_size, fontweight="bold", color=title_color, zorder=4)

def edge(ax, p1, p2, color, rad=0.0, lw=1.7, ls="-", ms=15, shrinkA=2, shrinkB=2, z=1):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=ms, lw=lw, color=color, linestyle=ls,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=shrinkA, shrinkB=shrinkB, zorder=z))

def label(ax, x, y, text, color=GREY, size=8.2, ha="center", va="center", rot=0, weight="normal", bg=False, z=6):
    bbox = dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88) if bg else None
    ax.text(x, y, text, ha=ha, va=va, fontsize=size, color=color, rotation=rot, fontweight=weight, zorder=z,
            linespacing=1.15, bbox=bbox)

def badge(ax, x, y, n, color=BLUE, r=1.55, size=8.2):
    ax.add_patch(Circle((x, y), r, fc=color, ec="white", lw=1.2, zorder=8))
    ax.text(x, y, str(n), ha="center", va="center", fontsize=size, color="white", fontweight="bold", zorder=9)

def _poly_edge(ax, points, color, ls="-", lw=1.7, ms=15, z=1):
    from matplotlib.path import Path as MPath

    codes = [MPath.MOVETO] + [MPath.LINETO] * (len(points) - 1)
    ax.add_patch(
        FancyArrowPatch(path=MPath(points, codes), arrowstyle="-|>", mutation_scale=ms, lw=lw, color=color,
                        linestyle=ls, zorder=z, shrinkA=0, shrinkB=0)
    )

def draw_flow(ax, scale=1.0):
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 111)
    ax.axis("off")
    fs = scale

    ax.add_patch(Circle((4, 91), 2.1, fc="#222222", ec="#222222", zorder=3))
    ax.text(4, 91, "START", ha="center", va="center", fontsize=6.8 * fs, color="white", fontweight="bold", zorder=4)
    box(ax, 18, 91, 14, 6.4, "load_next_visit", "pops next visit from queue\n(skips call if customer already DNC)", fc=LIGHT_GREY, ec=GREY, title_size=10.5 * fs, sub_size=6.9 * fs)
    box(ax, 40, 91, 14.5, 6.4, "calling_agent", "menu: press 1 / 2 / 3\nDTMF + voice (EN/HI/Hinglish)", title_size=10.5 * fs, sub_size=6.9 * fs)
    box(ax, 62, 91, 14.5, 6.4, "detail_agent", "collects problem, landmark, slot\n→ structured JSON (LangChain)", title_size=10.5 * fs, sub_size=6.9 * fs)
    box(ax, 84, 91, 14.5, 6.4, "rag_agent", "FAQ + price-list retriever\nanswers or refuses (grounded)", fc=LIGHT_PURPLE, ec=PURPLE, title_color="#3d2361", title_size=10.5 * fs, sub_size=6.9 * fs)
    box(ax, 84, 64, 15, 6.4, "human_handoff", "hand-off payload + customer line\n(urgent / unclear / not in KB / failed)", fc=LIGHT_RED, ec=RED, title_color="#7a1717", title_size=10.5 * fs, sub_size=6.9 * fs)
    box(ax, 48, 42, 15, 6.4, "finalize_visit", "Postgres: visits + call_responses\nMongo: transcript + extraction", fc=LIGHT_GREEN, ec=GREEN, title_color="#124726", title_size=10.5 * fs, sub_size=6.9 * fs)
    box(ax, 75, 42, 15.5, 6.4, "decision_agent", "builds tomorrow's schedule,\nfills freed slots, human tasks", fc=LIGHT_TEAL, ec=TEAL, title_color="#0a454b", title_size=10.5 * fs, sub_size=6.9 * fs)
    ax.add_patch(Circle((94.5, 42), 2.1, fc="#222222", ec="#222222", zorder=3))
    ax.text(94.5, 42, "END", ha="center", va="center", fontsize=6.8 * fs, color="white", fontweight="bold", zorder=4)

    edge(ax, (6.2, 91), (10.8, 91), BLUE)
    edge(ax, (25.1, 91), (32.6, 91), BLUE)
    label(ax, 28.85, 93.2, "next visit", BLUE, 7.4 * fs)
    edge(ax, (47.4, 91), (54.6, 91), BLUE)
    label(ax, 51.0, 93.6, "1 confirm or\n3 reschedule", BLUE, 7.4 * fs)
    edge(ax, (69.4, 91), (76.6, 91), PURPLE)
    label(ax, 73.0, 93.6, "customer\nquestion", PURPLE, 7.4 * fs)

    edge(ax, (76.8, 89.2), (69.4, 89.2), GREEN, rad=-0.45)
    label(ax, 73.0, 85.9, "grounded → continue", GREEN, 7.0 * fs, bg=True)

    edge(ax, (80.5, 94.4), (47.5, 94.4), GREEN, rad=0.17, ls="--")
    label(ax, 66.0, 101.1, "grounded → re-prompt menu (question asked at menu)", GREEN, 7.3 * fs)

    _poly_edge(ax, [(38.0, 94.4), (38.0, 106.2), (86.5, 106.2), (86.5, 94.4)], PURPLE, ls="--")
    label(ax, 62.5, 107.6, "question at the menu (voice / text) → rag_agent", PURPLE, 7.3 * fs)

    edge(ax, (36.0, 94.3), (43.3, 94.3), ORANGE, rad=-1.9, lw=1.6)
    label(ax, 34.2, 99.0, "wrong key / no answer\n(retries left)", ORANGE, 6.9 * fs, ha="right", bg=True)

    edge(ax, (37.0, 87.7), (44.2, 45.3), BLUE, rad=0.12)
    label(ax, 33.0, 65.0, "2 cancel or\nvoice \"do not call\"\n→ cancel + DNC flag", BLUE, 7.4 * fs)

    edge(ax, (42.0, 87.7), (77.5, 66.2), RED, rad=-0.12, ls=(0, (5, 2)))
    label(ax, 57.0, 70.6, "wrong key / no answer\n(max attempts reached)", RED, 7.4 * fs, bg=True)

    edge(ax, (66.0, 87.7), (81.0, 67.3), RED, ls=(0, (5, 2)))
    label(ax, 77.6, 78.0, "urgent (burning\nsmell/smoke/sparks)\nunclear slot, declined\nalternate, DNC", RED, 6.9 * fs)

    edge(ax, (85.5, 87.7), (85.5, 67.3), RED, ls=(0, (5, 2)))
    label(ax, 92.0, 77.0, "not grounded →\nsay \"I don't know\"\n+ hand-off", RED, 7.0 * fs)

    edge(ax, (58.0, 87.7), (50.8, 45.3), BLUE, rad=-0.10)
    label(ax, 49.2, 70.2, "details complete\n(confirm / reschedule)\ncancel reversal, DNC", BLUE, 7.4 * fs, bg=True)

    edge(ax, (80.8, 60.7), (55.4, 45.2), RED, rad=-0.12)
    label(ax, 68.0, 56.8, "hand-off queued", RED, 7.4 * fs, bg=True)

    edge(ax, (40.4, 43.0), (17.0, 87.6), GREY, rad=0.32, ls=(0, (5, 2)))
    label(ax, 20.6, 62.0, "visits remain\nin queue", GREY, 7.6 * fs, bg=True)

    edge(ax, (55.6, 42), (67.2, 42), TEAL, lw=2.0)
    label(ax, 61.4, 44.4, "all calls done", TEAL, 7.4 * fs)
    edge(ax, (82.8, 42), (92.3, 42), TEAL, lw=2.0)

    legend_items = [
        (Line2D([0], [0], color=BLUE, lw=2), "main / persistence flow"),
        (Line2D([0], [0], color=ORANGE, lw=2), "retry same node"),
        (Line2D([0], [0], color=PURPLE, lw=2, ls="--"), "question → RAG"),
        (Line2D([0], [0], color=GREEN, lw=2, ls="--"), "grounded answer"),
        (Line2D([0], [0], color=RED, lw=2, ls="--"), "human hand-off"),
        (Line2D([0], [0], color=GREY, lw=2, ls="--"), "loop / next visit"),
        (Line2D([0], [0], color=TEAL, lw=2), "schedule build"),
    ]
    ax.legend(handles=[h for h, _ in legend_items], labels=[t for _, t in legend_items], loc="lower left",
              bbox_to_anchor=(0.005, 0.245), ncol=7, fontsize=7.4 * fs, frameon=False, handlelength=2.2, columnspacing=1.0)

    ax.add_patch(FancyBboxPatch((2.0, 3.0), 96.0, 20.0, boxstyle="round,pad=0.25,rounding_size=1.0", fc="#eef7f8", ec=TEAL, lw=1.5, zorder=2))
    ax.text(4.0, 19.6, "Inside decision_agent (one transaction, then logs to MongoDB)", fontsize=9.4 * fs, fontweight="bold", color="#0a454b", zorder=4)
    steps = [
        "A · release rows of cancelled / DNC / rescheduled visits (status → 'cancelled')",
        "B · assign accepted reschedule targets (same technician if free, else lowest free tech)",
        "C · update kept visits: confirmed / unconfirmed / pending_human / urgent",
        "D · fill freed + open slots from waiting_list by priority, then slot preference",
        "E · send unclear/urgent/unanswered cases to human_tasks + one-line reasons in decision_logs",
    ]
    for i, line in enumerate(steps):
        ax.text(4.6, 16.0 - i * 2.75, line, fontsize=7.8 * fs, color="#173c40", zorder=4)
    ax.text(98.0, 5.0, "HARD GUARANTEE  UNIQUE (technician_id, visit_date, slot) WHERE status <> 'cancelled'",
            ha="right", va="bottom", fontsize=7.6 * fs, color="#7a1717", fontweight="bold", zorder=4)

def make_flow() -> None:
    fig = plt.figure(figsize=(15.5, 9.6))
    ax = fig.add_axes([0, 0, 1, 1])
    draw_flow(ax)
    fig.savefig(DOCS / "flow_diagram.png", dpi=170, facecolor="white")
    plt.close(fig)
    print("wrote docs/flow_diagram.png")

def draw_integration(ax, scale=1.0):
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    fs = scale

    box(ax, 17, 84, 27, 13, "Existing Booking Platform", "customers · bookings · technician slots\n(source of truth for visits)", fc=LIGHT_GREY, ec=GREY, title_size=10.5 * fs, sub_size=7.0 * fs)
    box(ax, 50, 50, 46, 38, "", fc="#f5f9fd", ec=BLUE)
    ax.text(50, 66.3, "FixFlow Voice Agent Service  (FastAPI + LangGraph)", ha="center", va="center", fontsize=10.2 * fs, fontweight="bold", color="#12314f", zorder=4)
    box(ax, 36, 57.5, 15, 8.5, "calling_agent", "menu · DTMF / voice", fc=LIGHT_BLUE, ec=BLUE, title_size=8.8 * fs, sub_size=6.6 * fs)
    box(ax, 53, 57.5, 15, 8.5, "detail_agent", "LLM extraction → JSON", fc=LIGHT_BLUE, ec=BLUE, title_size=8.8 * fs, sub_size=6.6 * fs)
    box(ax, 36, 44, 15, 8.5, "rag_agent", "FAQ + price list", fc=LIGHT_PURPLE, ec=PURPLE, title_size=8.8 * fs, sub_size=6.6 * fs)
    box(ax, 53, 44, 15, 8.5, "decision_agent", "schedule + hand-offs", fc=LIGHT_TEAL, ec=TEAL, title_size=8.8 * fs, sub_size=6.6 * fs)
    box(ax, 66.6, 57.5, 10.2, 8.5, "human\nhandoff", None, fc=LIGHT_RED, ec=RED, title_color="#7a1717", title_size=7.4 * fs)
    edge(ax, (43.6, 57.5), (45.4, 57.5), BLUE, ms=9 * fs)
    edge(ax, (45.4, 44), (43.6, 44), TEAL, ms=9 * fs)
    edge(ax, (53, 53.2), (53, 48.3), BLUE, ms=9 * fs)
    edge(ax, (36, 53.2), (36, 48.3), PURPLE, ms=9 * fs, ls="--")
    ax.text(50, 34.6, "LangGraph state: current visit · transcript · detail JSON · outcomes · decision summary", ha="center", va="center", fontsize=6.4 * fs, color="#33475b", zorder=4)

    box(ax, 86, 60, 21, 15, "Telephony", "Twilio / Exotel outbound call\nDTMF menu + speech (ASR/TTS)\ncall status events", fc=LIGHT_ORANGE, ec=ORANGE, title_color="#6b3a00", title_size=10.5 * fs, sub_size=6.9 * fs)
    box(ax, 15, 27, 24, 13, "Human Ops Console", "handoff queue · callbacks · DNC review\nGET /v1/human-tasks · PATCH resolve", fc=LIGHT_RED, ec=RED, title_color="#7a1717", title_size=10.0 * fs, sub_size=6.9 * fs)
    box(ax, 43, 16.5, 25, 15, "PostgreSQL 16", "customers · visits · technicians\nwaiting_list · call_responses\nfinal_schedule · human_tasks\npartial UNIQUE (tech, date, slot)", fc="#e6f0fa", ec=BLUE, title_size=10.0 * fs, sub_size=6.9 * fs)
    box(ax, 70, 16.5, 22, 15, "MongoDB 7", "call_transcripts · extracted_details\ndecision_logs · agent_runs\n(transcripts, structured JSON,\ndecision audit log)", fc="#eaf7ee", ec=GREEN, title_color="#124726", title_size=10.0 * fs, sub_size=6.9 * fs)
    box(ax, 91, 30, 15, 9, "LangSmith", "traces · debugging", fc=LIGHT_PURPLE, ec=PURPLE, title_color="#3d2361", title_size=9.2 * fs, sub_size=6.8 * fs)

    edge(ax, (26.0, 77.4), (34.0, 69.3), BLUE, rad=-0.12)
    edge(ax, (39.0, 69.3), (31.0, 77.4), GREY, rad=-0.12, ls=(0, (4, 2)))
    badge(ax, 25.5, 72.0, 1, BLUE, r=1.7 * fs, size=7.8 * fs)
    label(ax, 12.0, 68.2, "① scheduler: POST /v1/campaigns {date}\n    ↔ webhooks: booking.created/updated/cancelled\n    out: visit.confirmed · rescheduled · cancelled ·\n    unconfirmed · waitlist.promoted (HMAC, retries)", BLUE, 6.5 * fs, ha="center")

    edge(ax, (73.2, 60.6), (75.4, 62.0), ORANGE, ms=12 * fs)
    edge(ax, (75.5, 57.8), (73.2, 56.0), ORANGE, ms=12 * fs, ls=(0, (4, 2)))
    badge(ax, 74.5, 67.0, 2, ORANGE, r=1.7 * fs, size=7.8 * fs)
    label(ax, 90.5, 78.0, "② API: POST /calls (menu + language)\n    webhooks: /webhooks/telephony/voice\n    /speech (ASR text) · /status (no-answer)", ORANGE, 6.5 * fs)

    edge(ax, (43, 30.8), (43, 24.3), BLUE, ms=13 * fs)
    badge(ax, 39.6, 27.6, 3, BLUE, r=1.7 * fs, size=7.8 * fs)
    label(ax, 43.4, 27.5, "③ one transaction per decision:\n    release → reschedule →\n    assign → handoff", BLUE, 6.2 * fs, ha="left")

    edge(ax, (58.5, 30.8), (67.5, 24.3), GREEN, ms=13 * fs)
    badge(ax, 62.0, 29.4, 4, GREEN, r=1.7 * fs, size=7.8 * fs)
    label(ax, 70.6, 27.3, "④ transcripts + extracted JSON\n    + decision_logs + agent_runs", GREEN, 6.2 * fs, ha="left")

    edge(ax, (29.0, 36.5), (23.0, 33.8), RED, ms=12 * fs)
    edge(ax, (20.0, 33.7), (28.0, 36.3), GREY, ms=12 * fs, ls=(0, (4, 2)))
    badge(ax, 25.0, 39.6, 5, RED, r=1.7 * fs, size=7.8 * fs)
    label(ax, 12.5, 44.6, "⑤ human_tasks rows + webhook\n    human.escalated → ops console\n    resolve → rebook / callback", RED, 6.5 * fs)

    edge(ax, (62.5, 31.0), (83.4, 30.2), PURPLE, ms=12 * fs, ls=(0, (4, 2)))
    badge(ax, 74.6, 30.6, 6, PURPLE, r=1.7 * fs, size=7.8 * fs)
    label(ax, 89.0, 42.2, "⑥ LangSmith traces:\n    node runs, prompts,\n    structured outputs", PURPLE, 6.5 * fs)

    ax.add_patch(FancyBboxPatch((3, 1.4), 94, 5.6, boxstyle="round,pad=0.25,rounding_size=0.8", fc="#fff8f0", ec=ORANGE, lw=1.3, zorder=2))
    ax.text(5.0, 6.3, "FAILURE HANDLING", fontsize=7.0 * fs, fontweight="bold", color="#6b3a00", zorder=4, va="center")
    ax.text(5.0, 4.4, "no answer → 3 retries → unconfirmed + callback   ·   wrong key → 2 tries → callback   ·   LLM/STT error → deterministic fallback + needs_human",
            fontsize=6.1 * fs, color="#4a3520", va="center", zorder=4)
    ax.text(5.0, 2.5, "webhook duplicates/late events → idempotency key (call_sid + attempt) + signature check   ·   DB race → UNIQUE index → 409 → retry next slot / hold original",
            fontsize=6.1 * fs, color="#4a3520", va="center", zorder=4)

PAGE_NOTES = [
    ("APIs exposed by the agent service", [
        "POST /v1/campaigns {visit_date, visit_ids?, mode} → starts a run, returns run_id (scheduler / booking platform).",
        "GET  /v1/runs/{run_id} → status, counts, outcomes;  POST /v1/schedule/build {visit_date} → runs decision agent.",
        "GET  /v1/schedule?date=YYYY-MM-DD → final schedule by technician;  GET/PATCH /v1/human-tasks/{id} → ops console.",
        "Telephony webhooks: POST /webhooks/telephony/voice (TwiML/menu), /speech (ASR text), /status (answered, no-answer, completed).",
        "POST /v1/rag/ask {question} → grounded answer or {grounded:false, handoff_reason};  POST /v1/calls/{visit_id}/simulate for the text demo.",
    ]),
    ("Webhooks (in ↔ out)", [
        "In from booking platform: booking.created / booking.rescheduled / booking.cancelled / customer.updated (phone, DNC) → sync customers, visits, waiting_list.",
        "Out to booking platform: visit.confirmed / visit.rescheduled / visit.cancelled / visit.unconfirmed / waitlist.promoted / human.escalated. Signed with HMAC-SHA256, exponential retry for 24 h, event_id idempotency.",
        "Telephony → us: call.answered, dtmf.received (1/2/3/other), speech.transcript (hi/en), call.no_answer, call.completed, recording.ready.",
    ]),
    ("Database tables", [
        "PostgreSQL (operational, transactional): customers, visits, technicians, waiting_list, call_responses, final_schedule, human_tasks. "
        "final_schedule is protected by UNIQUE (technician_id, visit_date, slot) WHERE status <> 'cancelled' and UNIQUE (visit_id) WHERE status <> 'cancelled'.",
        "MongoDB (documents, audit, language data): call_transcripts {turns, final_outcome, rag_queries}, extracted_details {extracted JSON, per-turn analyses}, decision_logs {action, slot, human_handoff, reason}, agent_runs {trace_id, counts, local trace}.",
        "Trace id: LangSmith run_id is stored on call_responses.trace_id and decision_logs.trace_id so any call can be replayed in LangSmith / the JSON transcript.",
    ]),
    ("Failure handling", [
        "No answer / busy / failed → 3 attempts with backoff → visit unconfirmed, slot held, high-priority human callback; wrong key → 2 tries → callback.",
        "LLM timeout, invalid JSON or low confidence → 1 retry, then deterministic rule fallback; if still unsure set needs_human (never block the call).",
        "STT unclear / mixed language → one clarification, then human hand-off with raw quote; urgent (burning smell, smoke, sparks) → safety script + immediate escalation.",
        "RAG not grounded → say \"I don't have that information\", open human task; exact repair cost is never invented.",
        "Duplicate / late / replayed webhooks → idempotency on (call_sid, attempt, event_id); out-of-order events ignored by version timestamp; signature verified.",
        "DB race or duplicate slot → partial UNIQUE index rejects the second insert (UniqueViolation → 409); decision agent retries next free technician/slot inside a savepoint, else holds the original slot and opens a human task; schedule build is one transaction, idempotent per run_id and safe to re-run.",
        "Decision agent crash mid-run → transaction rolls back, re-run from checkpoint/DB state; human tasks unresolved by 20:00 → visit stays held at-risk and ops SOP calls before dispatch.",
        "Telephony provider outage → campaign stays queued, SMS fallback with confirmation link; LangSmith trace_id kept for incident review.",
    ]),
    ("Security & compliance",
        [
            "DNC check before every dial (customers.do_not_call) and DNC flag set immediately on request; no further calls. Recordings/transcripts retained 90 days, PII encrypted at rest, role-based access, consent line at call start.",
        ],
    ),
]

def make_one_pager() -> None:
    from textwrap import wrap

    fig = plt.figure(figsize=(8.27, 11.69))
    fig.patch.set_facecolor("white")

    fig.text(0.04, 0.984, "Integration Design — FixFlow Voice AI Agent  (one page)", fontsize=13.5, fontweight="bold", color="#12314f", va="top")
    subtitle = (
        "Plugs into an existing appliance-repair booking platform via APIs + webhooks; customers keep booking the way they already do. "
        "The demo runs on mock data as a text simulation; the same service runs against Twilio / Exotel for real calls (own or consented numbers only)."
    )
    sy = 0.9655
    for ln in wrap(subtitle, width=160):
        fig.text(0.04, sy, ln, fontsize=6.4, color="#33475b", va="top", family="DejaVu Sans")
        sy -= 0.0085
    for i, color in enumerate(["#1f4e79", "#6a3d9a", "#1e6b3a", "#c46a00", "#b22222"]):
        fig.add_artist(Line2D([0.04 + i * 0.049, 0.085 + i * 0.049], [sy - 0.001, sy - 0.001], color=color, lw=2.0, transform=fig.transFigure))

    diag_top = sy - 0.007
    diag_height = 0.94 * 8.27 * (9 / 16) / 11.69
    dax = fig.add_axes([0.03, diag_top - diag_height, 0.94, diag_height])
    draw_integration(dax, scale=0.72)

    col_x = [0.04, 0.515]
    y = [diag_top - diag_height - 0.012, diag_top - diag_height - 0.012]
    col = 0
    line_h = 0.0118
    heading_h = 0.0168

    def chars_for(fontsize: float) -> int:
        return int(0.445 * 8.27 * 72 / (fontsize * 0.50))

    for heading, bullets in PAGE_NOTES:
        text_lines: list[tuple[str, bool]] = [(heading, True)]
        for b in bullets:
            wrapped = wrap("• " + b, width=chars_for(6.45))
            text_lines += [(ln, False) for ln in wrapped]
        needed = sum(heading_h if h else line_h for _, h in text_lines) + 0.009
        if y[col] - needed < 0.045 and col == 0:
            col = 1
        cy = y[col]
        for ln, is_heading in text_lines:
            if is_heading:
                fig.text(col_x[col], cy, ln, fontsize=7.7, fontweight="bold", color="#12314f", va="top", family="DejaVu Sans")
                cy -= heading_h
            else:
                fig.text(col_x[col], cy, ln, fontsize=6.45, color="#1f2a33", va="top", family="DejaVu Sans")
                cy -= line_h
        y[col] = cy - 0.007

    footer = (
        "Design choices: PostgreSQL owns anything that must be correct under concurrency (slots, constraints, transactions); "
        "MongoDB owns append-only, schema-flexible evidence (transcripts, extracted JSON, decision logs). "
        "Demo traces: LangSmith project 'fixflow-voice-agent' (run names successful-call-C10-confirmed and failed-call-C01-wrong-key); local copies in artifacts/traces/."
    )
    fy = 0.022
    for ln in wrap(footer, width=196):
        fig.text(0.04, fy, ln, fontsize=5.7, color="#555555", va="bottom", family="DejaVu Sans")
        fy -= 0.0085

    fig.savefig(DOCS / "integration_design.png", dpi=170, facecolor="white")
    plt.close(fig)
    print("wrote docs/integration_design.png")

if __name__ == "__main__":
    make_flow()
    make_one_pager()
