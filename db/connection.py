"""Open a connection to the project's database."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def connect() -> psycopg.Connection:
    # A DATABASE_URL already set in the shell wins over the one in .env.
    load_dotenv(ENV_FILE)
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env.")
    return psycopg.connect(url, connect_timeout=5)
