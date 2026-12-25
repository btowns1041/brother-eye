-- Every table in Brother Eye. Names match ontology/ontology.yaml.
-- Run with:  python -m db.create_tables
--
-- Safe to run again: it adds what is missing and leaves existing tables and
-- data alone. It does not change a table that already exists, so changing a
-- column means rebuilding the database (see db/README.md).

-- People and drones

CREATE TABLE IF NOT EXISTS users (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      text NOT NULL UNIQUE,
    display_name  text NOT NULL,
    password_hash text NOT NULL,  -- never listed in the ontology
    role          text NOT NULL CHECK (role IN ('operator', 'viewer')),
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- One row per signed-in browser. Only a hash of the token is stored, so a copy
-- of this table cannot be used to sign in. Never listed in the ontology.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash text PRIMARY KEY,
    user_id    bigint NOT NULL REFERENCES users (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS drones (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    callsign      text NOT NULL UNIQUE,
    model         text NOT NULL,
    max_speed_mps double precision NOT NULL CHECK (max_speed_mps > 0),
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- Flights and their GPS reports

CREATE TABLE IF NOT EXISTS flights (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    drone_id   bigint NOT NULL REFERENCES drones (id),
    started_at timestamptz NOT NULL,
    ended_at   timestamptz,  -- empty while the drone is still flying
    status     text NOT NULL DEFAULT 'in_progress'
               CHECK (status IN ('in_progress', 'completed')),
    CHECK (ended_at >= started_at)
);

CREATE INDEX IF NOT EXISTS flights_drone_id_idx
    ON flights (drone_id);

CREATE TABLE IF NOT EXISTS positions (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    flight_id   bigint NOT NULL REFERENCES flights (id),
    recorded_at timestamptz NOT NULL,
    received_at timestamptz NOT NULL,
    latitude    double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude   double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    altitude_m  double precision NOT NULL,
    speed_mps   double precision NOT NULL CHECK (speed_mps >= 0),
    heading_deg double precision NOT NULL
                CHECK (heading_deg >= 0 AND heading_deg < 360),
    source      text NOT NULL CHECK (source IN ('simulator', 'opensky'))
);

-- The detector reads one flight at a time, in time order.
CREATE INDEX IF NOT EXISTS positions_flight_id_recorded_at_idx
    ON positions (flight_id, recorded_at);

-- Alerts and what people decided

CREATE TABLE IF NOT EXISTS alerts (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    flight_id        bigint NOT NULL REFERENCES flights (id),
    alert_type       text NOT NULL CHECK (alert_type IN
                     ('gps_spoofing', 'jamming', 'command_attack')),
    score            double precision NOT NULL,
    reason           text NOT NULL,
    suggested_action text NOT NULL,
    status           text NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'approved', 'rejected')),
    window_start     timestamptz NOT NULL,
    window_end       timestamptz NOT NULL,
    raised_by        text NOT NULL DEFAULT 'rules'
                     CHECK (raised_by IN ('rules', 'model')),
    created_at       timestamptz NOT NULL DEFAULT now(),
    CHECK (window_end >= window_start)
);

-- Databases made before Phase 3 get the new column and the two new alert types.
-- Safe to rerun: each run replaces the rule with the same one.
ALTER TABLE alerts ADD COLUMN IF NOT EXISTS raised_by text NOT NULL
    DEFAULT 'rules' CHECK (raised_by IN ('rules', 'model'));
ALTER TABLE alerts DROP CONSTRAINT IF EXISTS alerts_alert_type_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_alert_type_check
    CHECK (alert_type IN ('gps_spoofing', 'jamming', 'command_attack'));

CREATE INDEX IF NOT EXISTS alerts_flight_id_idx
    ON alerts (flight_id);

CREATE TABLE IF NOT EXISTS decisions (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_id   bigint NOT NULL UNIQUE REFERENCES alerts (id),  -- one final decision
    user_id    bigint NOT NULL REFERENCES users (id),
    decision   text NOT NULL CHECK (decision IN ('approved', 'rejected')),
    reason     text,
    decided_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS decisions_user_id_idx
    ON decisions (user_id);

-- What the AI agent suggests for an alert. A suggestion changes nothing: only an
-- operator's row in decisions does.
CREATE TABLE IF NOT EXISTS proposals (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_id   bigint NOT NULL REFERENCES alerts (id),
    action     text NOT NULL CHECK (action IN ('ignore_gps', 'switch_radio_link',
               'block_command_source', 'verify_with_operator', 'no_action')),
    reason     text NOT NULL,
    model      text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS proposals_alert_id_idx
    ON proposals (alert_id);

-- Audit log: rows can be added, never changed or removed

CREATE TABLE IF NOT EXISTS audit_log (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    user_id    bigint REFERENCES users (id),  -- empty when the system acted
    action     text NOT NULL,                 -- for example 'alert.approved'
    alert_id   bigint REFERENCES alerts (id),
    details    jsonb NOT NULL DEFAULT '{}'
);

CREATE OR REPLACE FUNCTION block_audit_log_changes() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only';
END;
$$;

CREATE OR REPLACE TRIGGER audit_log_append_only
BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
FOR EACH STATEMENT EXECUTE FUNCTION block_audit_log_changes();

-- The answer key: one row per attacked position.
-- Only the simulator writes this, and only evaluation code reads it.

CREATE TABLE IF NOT EXISTS attack_labels (
    position_id bigint PRIMARY KEY REFERENCES positions (id),
    attack_type text NOT NULL CHECK (attack_type IN ('gps_spoofing'))
);

-- How the GPS was faked, so evaluation can report each technique separately:
-- 'jump' moves the position suddenly, 'drift' pulls it away slowly. Added in
-- Phase 2; existing rows were all jumps. Safe to rerun.
ALTER TABLE attack_labels ADD COLUMN IF NOT EXISTS technique text NOT NULL
    DEFAULT 'jump' CHECK (technique IN ('jump', 'drift'));

-- The same answer key for every attack type, as one window per attack. Jamming
-- needs this: a lost report has no position to put a label on.
CREATE TABLE IF NOT EXISTS attack_windows (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    flight_id   bigint NOT NULL REFERENCES flights (id),
    attack_type text NOT NULL
                CHECK (attack_type IN ('gps_spoofing', 'jamming', 'command_attack')),
    technique   text NOT NULL,
    started_at  timestamptz NOT NULL,
    ended_at    timestamptz NOT NULL,
    CHECK (ended_at >= started_at)
);

-- Commands sent to a drone, and when each of its reports was sent and received

CREATE TABLE IF NOT EXISTS commands (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    flight_id    bigint NOT NULL REFERENCES flights (id),
    command_type text NOT NULL,
    source       text NOT NULL,
    issued_at    timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS commands_flight_id_issued_at_idx
    ON commands (flight_id, issued_at);

CREATE TABLE IF NOT EXISTS telemetry_messages (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    flight_id       bigint NOT NULL REFERENCES flights (id),
    sequence_number bigint NOT NULL,
    sent_at         timestamptz NOT NULL,
    received_at     timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS telemetry_messages_flight_id_sequence_number_idx
    ON telemetry_messages (flight_id, sequence_number);
