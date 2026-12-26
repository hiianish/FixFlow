DROP TABLE IF EXISTS human_tasks CASCADE;
DROP TABLE IF EXISTS call_responses CASCADE;
DROP TABLE IF EXISTS final_schedule CASCADE;
DROP TABLE IF EXISTS waiting_list CASCADE;
DROP TABLE IF EXISTS visits CASCADE;
DROP TABLE IF EXISTS customers CASCADE;
DROP TABLE IF EXISTS technicians CASCADE;

CREATE TABLE technicians (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    skills      TEXT[] NOT NULL DEFAULT '{}',
    active      BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE customers (
    id                 TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    phone              TEXT NOT NULL UNIQUE,
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'hi')),
    do_not_call        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE visits (
    id               TEXT PRIMARY KEY,
    customer_id      TEXT NOT NULL REFERENCES customers(id),
    visit_date       DATE NOT NULL,
    initial_slot     TEXT NOT NULL CHECK (initial_slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    appliance_type   TEXT,
    reported_issue   TEXT,
    landmark         TEXT,
    preferred_slot   TEXT CHECK (preferred_slot IS NULL OR preferred_slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    language         TEXT,
    status           TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN (
                         'scheduled', 'confirmed', 'rescheduled', 'cancelled', 'unconfirmed',
                         'pending_human', 'urgent_escalated', 'do_not_call', 'waitlist_scheduled')),
    call_outcome     TEXT,
    source           TEXT NOT NULL DEFAULT 'booking' CHECK (source IN ('booking', 'waitlist')),
    priority         TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE waiting_list (
    id                 TEXT PRIMARY KEY,
    customer_id        TEXT NOT NULL REFERENCES customers(id),
    visit_date         DATE NOT NULL,
    appliance_type     TEXT,
    reported_issue     TEXT,
    preferred_slot     TEXT CHECK (preferred_slot IS NULL OR preferred_slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    flexible           BOOLEAN NOT NULL DEFAULT FALSE,
    priority           INTEGER NOT NULL CHECK (priority > 0),  -- lower number = higher priority
    requested_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    status             TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'scheduled', 'cancelled')),
    converted_visit_id TEXT REFERENCES visits(id)
);

CREATE TABLE final_schedule (
    id            BIGSERIAL PRIMARY KEY,
    visit_id      TEXT NOT NULL REFERENCES visits(id),
    technician_id TEXT NOT NULL REFERENCES technicians(id),
    visit_date    DATE NOT NULL,
    slot          TEXT NOT NULL CHECK (slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    status        TEXT NOT NULL DEFAULT 'scheduled',
    priority      TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    note          TEXT,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_final_schedule_technician_slot
    ON final_schedule (technician_id, visit_date, slot)
    WHERE status <> 'cancelled';

CREATE UNIQUE INDEX uq_final_schedule_active_visit
    ON final_schedule (visit_id)
    WHERE status <> 'cancelled';

CREATE INDEX ix_final_schedule_date ON final_schedule (visit_date);

CREATE TABLE call_responses (
    id            BIGSERIAL PRIMARY KEY,
    run_id        TEXT,
    visit_id      TEXT NOT NULL REFERENCES visits(id),
    customer_id   TEXT NOT NULL REFERENCES customers(id),
    attempt_no    INTEGER NOT NULL,
    phase         TEXT NOT NULL CHECK (phase IN ('menu', 'detail')),
    channel       TEXT NOT NULL DEFAULT 'simulated',
    dtmf_key      TEXT,
    outcome       TEXT NOT NULL,
    customer_text TEXT,
    agent_reply   TEXT,
    language      TEXT,
    trace_id      TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ix_call_responses_visit ON call_responses (visit_id);
CREATE INDEX ix_call_responses_run ON call_responses (run_id);

CREATE TABLE human_tasks (
    id          BIGSERIAL PRIMARY KEY,
    run_id      TEXT,
    visit_id    TEXT REFERENCES visits(id),
    customer_id TEXT REFERENCES customers(id),
    kind        TEXT NOT NULL,
    priority    TEXT NOT NULL CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    reason      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in_progress', 'done')),
    payload     JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX ix_human_tasks_run ON human_tasks (run_id);
