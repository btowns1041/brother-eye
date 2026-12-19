"""Check that the tables match the ontology and protect the records."""

import re

import psycopg
import pytest

from db.create_tables import SCHEMA_FILE
from ontology.loader import load_ontology

ONTOLOGY = load_ontology()

POSTGRES_TYPES = {
    "string": "text",
    "enum": "text",
    "integer": "bigint",
    "float": "double precision",
    "boolean": "boolean",
    "timestamp": "timestamp with time zone",
}


def read_columns(db, table):
    """Return {column name: (type, required)}."""
    rows = db.execute(
        """
        SELECT column_name, data_type, is_nullable = 'NO'
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = %s
        """,
        (table,),
    ).fetchall()
    return {name: (data_type, required) for name, data_type, required in rows}


def read_allowed_values(db, table, column):
    """Return the values that the column's CHECK constraint allows."""
    row = db.execute(
        """
        SELECT pg_get_constraintdef(c.oid)
        FROM pg_constraint c
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND c.conkey = ARRAY[a.attnum]
        WHERE c.contype = 'c' AND c.conrelid = %s::regclass AND a.attname = %s
        """,
        (table, column),
    ).fetchone()
    return set(re.findall(r"'([^']*)'::text", row[0])) if row else set()


def read_foreign_keys(db, table):
    """Return {column name: table it points to}."""
    rows = db.execute(
        """
        SELECT a.attname, target.relname
        FROM pg_constraint c
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND c.conkey = ARRAY[a.attnum]
        JOIN pg_class target ON target.oid = c.confrelid
        WHERE c.contype = 'f' AND c.conrelid = %s::regclass
        """,
        (table,),
    ).fetchall()
    return dict(rows)


def check_properties(db, table, properties):
    columns = read_columns(db, table)
    for name, prop in properties.items():
        assert columns[name] == (POSTGRES_TYPES[prop.type], prop.required), name
        if prop.type == "enum":
            assert read_allowed_values(db, table, name) == set(prop.values), name


@pytest.mark.parametrize("name", ONTOLOGY.object_types)
def test_table_matches_object_type(db, name):
    object_type = ONTOLOGY.object_types[name]
    # The password hash is the one column deliberately left out of the ontology.
    hidden = {"password_hash"} if object_type.table == "users" else set()

    columns = read_columns(db, object_type.table)
    assert set(columns) == set(object_type.properties) | hidden
    check_properties(db, object_type.table, object_type.properties)


@pytest.mark.parametrize("name", ONTOLOGY.link_types)
def test_link_has_its_foreign_keys(db, name):
    link = ONTOLOGY.link_types[name]
    from_table = ONTOLOGY.object_types[link.from_object].table
    to_table = ONTOLOGY.object_types[link.to_object].table

    if link.foreign_key:
        keys = read_foreign_keys(db, link.foreign_key.table)
        assert keys[link.foreign_key.column] == from_table
    elif link.link_table:
        keys = read_foreign_keys(db, link.link_table.table)
        assert keys[link.link_table.from_column] == from_table
        assert keys[link.link_table.to_column] == to_table
        check_properties(db, link.link_table.table, link.properties)
    else:
        assert link.computed  # worked out by a query, so nothing is stored


@pytest.fixture
def alert_and_user(db):
    """Add one alert and one operator. Return their IDs."""
    user_id = db.execute(
        "INSERT INTO users (username, display_name, password_hash, role)"
        " VALUES ('test', 'Test Operator', 'not-a-real-hash', 'operator') RETURNING id"
    ).fetchone()[0]
    drone_id = db.execute(
        "INSERT INTO drones (callsign, model, max_speed_mps)"
        " VALUES ('TEST-1', 'Quad', 20) RETURNING id"
    ).fetchone()[0]
    flight_id = db.execute(
        "INSERT INTO flights (drone_id, started_at) VALUES (%s, now()) RETURNING id",
        (drone_id,),
    ).fetchone()[0]
    alert_id = db.execute(
        "INSERT INTO alerts (flight_id, alert_type, score, reason, suggested_action,"
        " window_start, window_end)"
        " VALUES (%s, 'gps_spoofing', 0.9, 'Too fast', 'Return to home', now(), now())"
        " RETURNING id",
        (flight_id,),
    ).fetchone()[0]
    return alert_id, user_id


def test_alert_can_only_be_decided_once(db, alert_and_user):
    insert = "INSERT INTO decisions (alert_id, user_id, decision) VALUES (%s, %s, %s)"
    db.execute(insert, (*alert_and_user, "approved"))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute(insert, (*alert_and_user, "rejected"))


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE audit_log SET action = 'changed'",
        "DELETE FROM audit_log",
        "TRUNCATE audit_log",
    ],
)
def test_audit_log_cannot_be_changed(db, change):
    db.execute("INSERT INTO audit_log (action) VALUES ('test.event')")
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        db.execute(change)


def test_schema_can_run_twice(db):
    # create_tables runs the whole file again to add new tables.
    db.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
