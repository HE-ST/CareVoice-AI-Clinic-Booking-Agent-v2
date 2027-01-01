"""Add the tables an existing clinic database is missing."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ("patient_accounts.sql", "doctor_schedule.sql")


def main() -> None:
    load_dotenv(ROOT / ".env.local")
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        for name in MIGRATIONS:
            conn.execute((ROOT / "database" / name).read_text(encoding="utf-8"))
    print("Patient login and doctor timing tables are ready.")


if __name__ == "__main__":
    main()
