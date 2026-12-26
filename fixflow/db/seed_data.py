from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

TECHNICIANS: list[dict[str, Any]] = [
    {"id": "T1", "name": "Suresh Yadav", "phone": "+91-9000000101", "skills": ["washing_machine", "refrigerator", "microwave"]},
    {"id": "T2", "name": "Anita Rao", "phone": "+91-9000000102", "skills": ["air_conditioner", "microwave", "water_heater"]},
    {"id": "T3", "name": "Joseph D'Souza", "phone": "+91-9000000103", "skills": ["refrigerator", "washing_machine", "air_conditioner"]},
]

CUSTOMERS: list[tuple[str, str, str, str]] = [
    ("C01", "Ramesh Iyer", "+91-9000000001", "en"),
    ("C02", "Sunita Sharma", "+91-9000000002", "en"),
    ("C03", "Aarti Deshmukh", "+91-9000000003", "en"),
    ("C04", "Vikram Patil", "+91-9000000004", "en"),
    ("C05", "Neha Kulkarni", "+91-9000000005", "en"),
    ("C06", "Imran Shaikh", "+91-9000000006", "en"),
    ("C07", "Priya Nair", "+91-9000000007", "en"),
    ("C08", "Karan Mehta", "+91-9000000008", "en"),
    ("C09", "Sanjay Gupta", "+91-9000000009", "hi"),
    ("C10", "Emily D'Souza", "+91-9000000010", "en"),
    ("C11", "Farah Khan", "+91-9000000011", "en"),
    ("C12", "Rohit Verma", "+91-9000000012", "en"),
    ("C13", "Meera Joshi", "+91-9000000013", "en"),
    ("C14", "Abdul Rahman", "+91-9000000014", "en"),
]

VISITS: list[dict[str, Any]] = [
    {"id": "V01", "customer_id": "C01", "slot": "09:00-11:00", "appliance_type": "washing_machine", "reported_issue": "not draining water", "source": "booking"},
    {"id": "V02", "customer_id": "C02", "slot": "11:00-13:00", "appliance_type": "refrigerator", "reported_issue": "making unusual noise", "source": "booking"},
    {"id": "V03", "customer_id": "C03", "slot": "14:00-16:00", "appliance_type": "microwave", "reported_issue": "not heating", "source": "booking"},
    {"id": "V04", "customer_id": "C04", "slot": "16:00-18:00", "appliance_type": "washing_machine", "reported_issue": "not draining water", "source": "booking"},
    {"id": "V05", "customer_id": "C05", "slot": "16:00-18:00", "appliance_type": "air_conditioner", "reported_issue": "not cooling", "source": "booking"},
    {"id": "V06", "customer_id": "C06", "slot": "11:00-13:00", "appliance_type": "microwave", "reported_issue": "not heating", "source": "booking"},
    {"id": "V07", "customer_id": "C07", "slot": "11:00-13:00", "appliance_type": "refrigerator", "reported_issue": "not cooling", "source": "booking"},
    {"id": "V08", "customer_id": "C08", "slot": "14:00-16:00", "appliance_type": "water_heater", "reported_issue": "leaking", "source": "booking"},
    {"id": "V09", "customer_id": "C09", "slot": "09:00-11:00", "appliance_type": "refrigerator", "reported_issue": "not working properly", "source": "booking"},
    {"id": "V10", "customer_id": "C10", "slot": "09:00-11:00", "appliance_type": "washing_machine", "reported_issue": "not spinning", "source": "booking"},
]

INITIAL_SCHEDULE: list[tuple[str, str, str]] = [
    ("V01", "T1", "09:00-11:00"),
    ("V02", "T1", "11:00-13:00"),
    ("V03", "T1", "14:00-16:00"),
    ("V04", "T1", "16:00-18:00"),
    ("V09", "T2", "09:00-11:00"),
    ("V06", "T2", "11:00-13:00"),
    ("V08", "T2", "14:00-16:00"),
    ("V05", "T2", "16:00-18:00"),
    ("V10", "T3", "09:00-11:00"),
    ("V07", "T3", "11:00-13:00"),
]

WAITING_LIST: list[dict[str, Any]] = [
    {"id": "W01", "customer_id": "C11", "appliance_type": "washing_machine", "reported_issue": "not draining water", "preferred_slot": "14:00-16:00", "flexible": False, "priority": 1},
    {"id": "W02", "customer_id": "C12", "appliance_type": "air_conditioner", "reported_issue": "not cooling", "preferred_slot": "14:00-16:00", "flexible": False, "priority": 2},
    {"id": "W03", "customer_id": "C13", "appliance_type": "microwave", "reported_issue": "not heating", "preferred_slot": "16:00-18:00", "flexible": False, "priority": 3},
    {"id": "W04", "customer_id": "C14", "appliance_type": "refrigerator", "reported_issue": "not cooling", "preferred_slot": None, "flexible": True, "priority": 4},
]

def seed_postgres(store, visit_date) -> None:
    with store.connection() as conn:
        for tech in TECHNICIANS:
            conn.execute(
                "INSERT INTO technicians (id, name, phone, skills) VALUES (%s, %s, %s, %s)",
                (tech["id"], tech["name"], tech["phone"], tech["skills"]),
            )
        for cid, name, phone, lang in CUSTOMERS:
            conn.execute(
                "INSERT INTO customers (id, name, phone, preferred_language) VALUES (%s, %s, %s, %s)",
                (cid, name, phone, lang),
            )
        for v in VISITS:
            conn.execute(
                """INSERT INTO visits (id, customer_id, visit_date, initial_slot, appliance_type, reported_issue, status, source)
                   VALUES (%s, %s, %s, %s, %s, %s, 'scheduled', %s)""",
                (v["id"], v["customer_id"], visit_date, v["slot"], v["appliance_type"], v["reported_issue"], v["source"]),
            )
        for visit_id, tech_id, slot in INITIAL_SCHEDULE:
            conn.execute(
                """INSERT INTO final_schedule (visit_id, technician_id, visit_date, slot, status, priority, note)
                   VALUES (%s, %s, %s, %s, 'scheduled', 'normal', 'existing booking')""",
                (visit_id, tech_id, visit_date, slot),
            )
        base = datetime.now(timezone.utc) - timedelta(days=2)
        for w in WAITING_LIST:
            conn.execute(
                """INSERT INTO waiting_list (id, customer_id, visit_date, appliance_type, reported_issue,
                                             preferred_slot, flexible, priority, requested_at, status)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'waiting')""",
                (
                    w["id"], w["customer_id"], visit_date, w["appliance_type"], w["reported_issue"],
                    w["preferred_slot"], w["flexible"], w["priority"], base + timedelta(hours=w["priority"]),
                ),
            )
