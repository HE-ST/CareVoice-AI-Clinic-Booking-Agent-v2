"""Database access for patient logins."""

from datetime import timedelta

import psycopg

from services.db import get_database_url

ACCOUNT_QUERY = """
    SELECT p.id, p.full_name, p.phone, a.password_hash
    FROM patients p
    JOIN patient_accounts a ON a.patient_id = p.id
    WHERE a.password_hash IS NOT NULL
"""


def _account(row) -> dict | None:
    if row is None:
        return None
    return {
        "patient_id": row[0],
        "name": row[1],
        "phone": row[2],
        "password_hash": row[3],
    }


def get_account_by_phone(phone: str) -> dict | None:
    with psycopg.connect(get_database_url()) as conn:
        cur = conn.execute(ACCOUNT_QUERY + " AND p.phone = %s", (phone,))
        return _account(cur.fetchone())


def get_account(patient_id: int) -> dict | None:
    with psycopg.connect(get_database_url()) as conn:
        cur = conn.execute(ACCOUNT_QUERY + " AND p.id = %s", (patient_id,))
        return _account(cur.fetchone())


def create_account(name: str, phone: str, password_hash: str) -> dict | None:
    """Register a new patient. Returns None if the clinic already has the phone.

    An existing patient must use a code from staff instead. Otherwise anyone
    could type that patient's phone number and see their appointments.
    """
    with psycopg.connect(get_database_url()) as conn:
        row = conn.execute(
            """
            INSERT INTO patients (full_name, phone)
            VALUES (%s, %s)
            ON CONFLICT (phone) DO NOTHING
            RETURNING id
            """,
            (name, phone),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "INSERT INTO patient_accounts (patient_id, password_hash) VALUES (%s, %s)",
            (row[0], password_hash),
        )
        return _account((row[0], name, phone, password_hash))


def save_login_code(patient_id: int, code_hash: str, valid_for: timedelta) -> bool:
    """Store a one-time code, replacing any earlier one."""
    with psycopg.connect(get_database_url()) as conn:
        cur = conn.execute(
            """
            INSERT INTO patient_accounts
                (patient_id, login_code_hash, login_code_expires_at)
            SELECT id, %s, NOW() + %s FROM patients WHERE id = %s
            ON CONFLICT (patient_id) DO UPDATE
            SET login_code_hash = EXCLUDED.login_code_hash,
                login_code_expires_at = EXCLUDED.login_code_expires_at
            """,
            (code_hash, valid_for, patient_id),
        )
        return cur.rowcount == 1


def redeem_login_code(phone: str, code_hash: str, password_hash: str) -> dict | None:
    """Swap a valid code for a new password. The code only works once."""
    with psycopg.connect(get_database_url()) as conn:
        row = conn.execute(
            """
            UPDATE patient_accounts a
            SET password_hash = %s,
                login_code_hash = NULL,
                login_code_expires_at = NULL
            FROM patients p
            WHERE p.id = a.patient_id
              AND p.phone = %s
              AND a.login_code_hash = %s
              AND a.login_code_expires_at > NOW()
            RETURNING p.id, p.full_name, p.phone, a.password_hash
            """,
            (password_hash, phone, code_hash),
        ).fetchone()
        return _account(row)
