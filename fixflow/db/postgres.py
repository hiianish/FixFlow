from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from ..domain import SLOTS, SLOT_INDEX

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

def _split_sql(script: str) -> list[str]:
    lines = [line for line in script.splitlines() if not line.strip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]

class PostgresStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    @contextmanager
    def connection(self):
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            yield conn

    @contextmanager
    def _use(self, conn=None):
        if conn is not None:
            yield conn
        else:
            with self.connection() as c:
                yield c

    def ping(self) -> bool:
        try:
            with self.connection() as conn:
                conn.execute("SELECT 1")
            return True
        except Exception:
            return False

    def init_schema(self) -> None:
        with self.connection() as conn:
            for statement in _split_sql(SCHEMA_PATH.read_text(encoding="utf-8")):
                conn.execute(statement)

    def get_visit_bundle(self, visit_id: str, conn=None) -> dict[str, Any] | None:
        with self._use(conn) as c:
            row = c.execute(
                """SELECT v.id, v.customer_id, v.visit_date, v.initial_slot, v.appliance_type,
                          v.reported_issue, v.landmark, v.preferred_slot, v.language, v.status,
                          v.call_outcome, v.source, v.priority,
                          c.name AS customer_name, c.phone AS customer_phone,
                          c.preferred_language, c.do_not_call
                   FROM visits v JOIN customers c ON c.id = v.customer_id
                   WHERE v.id = %s""",
                (visit_id,),
            ).fetchone()
            if not row:
                return None
            sched = c.execute(
                """SELECT technician_id, slot, status, priority FROM final_schedule
                   WHERE visit_id = %s AND status <> 'cancelled' ORDER BY id DESC LIMIT 1""",
                (visit_id,),
            ).fetchone()
        return {
            "visit_id": row["id"],
            "customer_id": row["customer_id"],
            "visit_date": row["visit_date"].isoformat(),
            "initial_slot": row["initial_slot"],
            "appliance_type": row["appliance_type"],
            "reported_issue": row["reported_issue"],
            "landmark": row["landmark"],
            "preferred_slot": row["preferred_slot"],
            "status": row["status"],
            "call_outcome": row["call_outcome"],
            "priority": row["priority"],
            "schedule": (
                {"technician_id": sched["technician_id"], "slot": sched["slot"], "status": sched["status"]}
                if sched else None
            ),
            "customer": {
                "id": row["customer_id"],
                "name": row["customer_name"],
                "phone": row["customer_phone"],
                "preferred_language": row["preferred_language"],
                "do_not_call": row["do_not_call"],
            },
        }

    def list_booking_visit_ids(self, visit_date: date, conn=None) -> list[str]:
        with self._use(conn) as c:
            rows = c.execute(
                "SELECT id FROM visits WHERE visit_date = %s AND source = 'booking' ORDER BY id",
                (visit_date,),
            ).fetchall()
        return [r["id"] for r in rows]

    def get_active_schedule_row(self, visit_id: str, conn=None) -> dict[str, Any] | None:
        with self._use(conn) as c:
            return c.execute(
                """SELECT * FROM final_schedule
                   WHERE visit_id = %s AND status <> 'cancelled' ORDER BY id DESC LIMIT 1""",
                (visit_id,),
            ).fetchone()

    def get_technicians(self, conn=None) -> list[dict[str, Any]]:
        with self._use(conn) as c:
            return c.execute("SELECT * FROM technicians WHERE active ORDER BY id").fetchall()

    def slot_has_room(self, visit_id: str, visit_date: date, slot: str, conn=None) -> bool:
        with self._use(conn) as c:
            own = c.execute(
                "SELECT slot FROM final_schedule WHERE visit_id = %s AND status <> 'cancelled'",
                (visit_id,),
            ).fetchone()
            if own and own["slot"] == slot:
                return True
            occupied = c.execute(
                """SELECT count(*) AS n FROM final_schedule
                   WHERE visit_date = %s AND slot = %s AND status <> 'cancelled'""",
                (visit_date, slot),
            ).fetchone()["n"]
            total = c.execute("SELECT count(*) AS n FROM technicians WHERE active").fetchone()["n"]
        return occupied < total

    def open_slots(self, visit_date: date, conn=None) -> list[dict[str, str]]:
        with self._use(conn) as c:
            occupied = {
                (r["technician_id"], r["slot"])
                for r in c.execute(
                    """SELECT technician_id, slot FROM final_schedule
                       WHERE visit_date = %s AND status <> 'cancelled'""",
                    (visit_date,),
                ).fetchall()
            }
            techs = [r["id"] for r in c.execute("SELECT id FROM technicians WHERE active ORDER BY id").fetchall()]
        result = []
        for slot in SLOTS:
            for tech_id in techs:
                if (tech_id, slot) not in occupied:
                    result.append({"slot": slot, "technician_id": tech_id})
        return result

    def choose_technician(
        self,
        visit_date: date,
        slot: str,
        preferred_technician: str | None = None,
        exclude_visit_id: str | None = None,
        conn=None,
    ) -> str | None:
        with self._use(conn) as c:
            occupied = {
                r["technician_id"]
                for r in c.execute(
                    """SELECT technician_id FROM final_schedule
                       WHERE visit_date = %s AND slot = %s AND status <> 'cancelled' AND visit_id <> %s""",
                    (visit_date, slot, exclude_visit_id or ""),
                ).fetchall()
            }
            techs = [r["id"] for r in c.execute("SELECT id FROM technicians WHERE active ORDER BY id").fetchall()]
        free = [t for t in techs if t not in occupied]
        if preferred_technician in free:
            return preferred_technician
        return free[0] if free else None

    def get_waiting_list(self, visit_date: date, status: str = "waiting", conn=None) -> list[dict[str, Any]]:
        with self._use(conn) as c:
            return c.execute(
                """SELECT w.*, cu.name AS customer_name
                   FROM waiting_list w JOIN customers cu ON cu.id = w.customer_id
                   WHERE w.visit_date = %s AND w.status = %s
                   ORDER BY w.priority ASC, w.requested_at ASC""",
                (visit_date, status),
            ).fetchall()

    def next_visit_id(self, conn=None) -> str:
        with self._use(conn) as c:
            row = c.execute(
                "SELECT COALESCE(MAX(CAST(SUBSTRING(id FROM 2) AS INTEGER)), 0) AS n FROM visits WHERE id ~ '^V[0-9]+$'"
            ).fetchone()
        return f"V{int(row['n']) + 1:02d}"

    def schedule_by_technician(self, visit_date: date, conn=None) -> list[dict[str, Any]]:
        with self._use(conn) as c:
            return c.execute(
                """SELECT t.id            AS technician_id,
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
                   WHERE fs.visit_date = %s
                     AND fs.status <> 'cancelled'
                   ORDER BY t.id, fs.slot""",
                (visit_date,),
            ).fetchall()

    def all_visit_rows(self, visit_date: date, conn=None) -> list[dict[str, Any]]:
        with self._use(conn) as c:
            return c.execute(
                """SELECT v.id, v.customer_id, c.name AS customer_name, v.initial_slot, v.appliance_type,
                          v.reported_issue, v.landmark, v.preferred_slot, v.language, v.status,
                          v.call_outcome, v.source, v.priority, v.updated_at,
                          fs.technician_id, fs.slot AS schedule_slot, fs.status AS schedule_status
                   FROM visits v
                   JOIN customers c ON c.id = v.customer_id
                   LEFT JOIN final_schedule fs
                          ON fs.visit_id = v.id AND fs.status <> 'cancelled'
                   WHERE v.visit_date = %s
                   ORDER BY v.id""",
                (visit_date,),
            ).fetchall()

    def call_responses_for_run(self, run_id: str, conn=None) -> list[dict[str, Any]]:
        with self._use(conn) as c:
            return c.execute(
                """SELECT r.*, c.name AS customer_name FROM call_responses r
                   JOIN customers c ON c.id = r.customer_id
                   WHERE r.run_id = %s ORDER BY r.id""",
                (run_id,),
            ).fetchall()

    def human_tasks_for_run(self, run_id: str, conn=None) -> list[dict[str, Any]]:
        with self._use(conn) as c:
            return c.execute(
                """SELECT h.*, c.name AS customer_name, v.call_outcome FROM human_tasks h
                   LEFT JOIN customers c ON c.id = h.customer_id
                   LEFT JOIN visits v ON v.id = h.visit_id
                   WHERE h.run_id = %s
                   ORDER BY CASE h.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,
                            h.visit_id""",
                (run_id,),
            ).fetchall()

    def update_visit_after_call(
        self,
        visit_id: str,
        *,
        status: str,
        call_outcome: str,
        appliance_type: str | None = None,
        reported_issue: str | None = None,
        landmark: str | None = None,
        preferred_slot: str | None = None,
        language: str | None = None,
        priority: str = "normal",
        conn=None,
    ) -> None:
        with self._use(conn) as c:
            c.execute(
                """UPDATE visits SET
                       status = %s,
                       call_outcome = %s,
                       appliance_type = COALESCE(%s, appliance_type),
                       reported_issue = COALESCE(%s, reported_issue),
                       landmark = COALESCE(%s, landmark),
                       preferred_slot = COALESCE(%s, preferred_slot),
                       language = COALESCE(%s, language),
                       priority = %s,
                       updated_at = now()
                   WHERE id = %s""",
                (status, call_outcome, appliance_type, reported_issue, landmark, preferred_slot,
                 language, priority, visit_id),
            )

    def set_customer_do_not_call(self, customer_id: str, conn=None) -> None:
        with self._use(conn) as c:
            c.execute("UPDATE customers SET do_not_call = TRUE WHERE id = %s", (customer_id,))

    def insert_call_response(self, conn, row: dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO call_responses
                   (run_id, visit_id, customer_id, attempt_no, phase, channel, dtmf_key, outcome,
                    customer_text, agent_reply, language, trace_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                row.get("run_id"), row["visit_id"], row["customer_id"], row["attempt_no"], row["phase"],
                row.get("channel", "simulated"), row.get("dtmf_key"), row["outcome"], row.get("customer_text"),
                row.get("agent_reply"), row.get("language"), row.get("trace_id"),
            ),
        )

    def insert_human_task(self, conn, task: dict[str, Any]) -> int:
        row = conn.execute(
            """INSERT INTO human_tasks (run_id, visit_id, customer_id, kind, priority, reason, payload)
               VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb) RETURNING id""",
            (
                task.get("run_id"), task.get("visit_id"), task.get("customer_id"), task["kind"],
                task["priority"], task["reason"], json.dumps(task.get("payload", {}), ensure_ascii=False, default=str),
            ),
        ).fetchone()
        return int(row["id"])

    def insert_schedule_row(
        self,
        conn,
        *,
        visit_id: str,
        technician_id: str,
        visit_date: date,
        slot: str,
        status: str,
        priority: str = "normal",
        note: str | None = None,
    ) -> int:
        row = conn.execute(
            """INSERT INTO final_schedule (visit_id, technician_id, visit_date, slot, status, priority, note)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (visit_id, technician_id, visit_date, slot, status, priority, note),
        ).fetchone()
        return int(row["id"])

    def update_schedule_row(
        self,
        conn,
        row_id: int,
        *,
        status: str | None = None,
        priority: str | None = None,
        note: str | None = None,
    ) -> None:
        conn.execute(
            """UPDATE final_schedule SET
                   status = COALESCE(%s, status),
                   priority = COALESCE(%s, priority),
                   note = COALESCE(%s, note),
                   updated_at = now()
               WHERE id = %s""",
            (status, priority, note, row_id),
        )

    def cancel_schedule_row(self, conn, row_id: int, note: str | None = None) -> None:
        conn.execute(
            "UPDATE final_schedule SET status = 'cancelled', note = %s, updated_at = now() WHERE id = %s",
            (note, row_id),
        )

    def create_waitlist_visit(
        self,
        conn,
        *,
        waitlist_row: dict[str, Any],
        visit_date: date,
        slot: str,
        technician_id: str,
    ) -> str:
        new_id = self.next_visit_id(conn)
        conn.execute(
            """INSERT INTO visits (id, customer_id, visit_date, initial_slot, appliance_type, reported_issue,
                                   preferred_slot, language, status, call_outcome, source, priority)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 'en', 'waitlist_scheduled', 'waitlist_assigned', 'waitlist', 'normal')""",
            (new_id, waitlist_row["customer_id"], visit_date, slot, waitlist_row["appliance_type"],
             waitlist_row["reported_issue"], slot),
        )
        conn.execute(
            "UPDATE waiting_list SET status = 'scheduled', converted_visit_id = %s WHERE id = %s",
            (new_id, waitlist_row["id"]),
        )
        return new_id

    def count_rows(self, table: str, conn=None) -> int:
        if table not in {"customers", "visits", "technicians", "waiting_list", "call_responses", "final_schedule", "human_tasks"}:
            raise ValueError(table)
        with self._use(conn) as c:
            return int(c.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"])
