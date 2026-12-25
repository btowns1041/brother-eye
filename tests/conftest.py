import os

import pytest

from db.connection import connect
from db.create_tables import SCHEMA_FILE


@pytest.fixture
def db():
    """Fresh, empty tables that vanish after the test.

    They are built in a separate schema and never committed, so the
    development data is not touched.
    """
    conn = connect()
    try:
        # Named after the process, so tests can run in parallel (pytest -n 4).
        schema = f"test_run_{os.getpid()}"
        conn.execute(f"CREATE SCHEMA {schema}")
        conn.execute(f"SET LOCAL search_path TO {schema}")
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        yield conn
    finally:
        conn.rollback()
        conn.close()
