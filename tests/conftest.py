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
        conn.execute("CREATE SCHEMA test_run")
        conn.execute("SET LOCAL search_path TO test_run")
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        yield conn
    finally:
        conn.rollback()
        conn.close()
