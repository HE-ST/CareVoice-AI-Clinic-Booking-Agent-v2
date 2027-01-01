import os
from pathlib import Path

import psycopg
import pytest

DATABASE_DIR = Path(__file__).resolve().parent.parent / "database"


@pytest.fixture
def db(monkeypatch):
    """A fresh clinic database.

    Set TEST_DATABASE_URL to an empty PostgreSQL database to run the tests that
    use it. They erase it, are skipped otherwise, and never use DATABASE_URL.
    """
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setenv("DATABASE_URL", url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        conn.execute((DATABASE_DIR / "schema.sql").read_text(encoding="utf-8"))
        # Migrations must be safe on a database that already has the tables.
        for name in ("patient_accounts.sql", "doctor_schedule.sql"):
            conn.execute((DATABASE_DIR / name).read_text(encoding="utf-8"))
        conn.execute("INSERT INTO doctors (full_name) VALUES ('Dr. Test')")
        conn.execute(
            "INSERT INTO patients (full_name, phone) VALUES ('Known', '9000000001')"
        )
        yield conn
