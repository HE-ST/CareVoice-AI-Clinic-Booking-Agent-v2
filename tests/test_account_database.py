"""Runs the account SQL on a throwaway database. See conftest.py."""

from datetime import timedelta

from services import account_service, booking_service

HOUR = timedelta(hours=1)


def test_signup_and_lookup(db):
    account = account_service.create_account("Asha", "9876543210", "hash")
    assert account == account_service.get_account(account["patient_id"])
    assert account == account_service.get_account_by_phone("9876543210")
    assert account_service.create_account("Copy", "9876543210", "other") is None
    assert account_service.create_account("Copy", "9000000001", "other") is None
    assert account_service.get_account_by_phone("9000000001") is None


def test_login_codes(db):
    redeem = account_service.redeem_login_code
    assert account_service.save_login_code(999, "code", HOUR) is False
    assert account_service.save_login_code(1, "old", HOUR)
    assert account_service.save_login_code(1, "code", HOUR)
    assert redeem("9000000001", "old", "hash") is None
    assert redeem("9876543210", "code", "hash") is None
    assert redeem("9000000001", "code", "hash")["name"] == "Known"
    assert redeem("9000000001", "code", "again") is None
    assert account_service.save_login_code(1, "expired", -HOUR)
    assert redeem("9000000001", "expired", "again") is None
    assert account_service.get_account(1)["password_hash"] == "hash"


def test_patients_only_see_their_own_appointments(db):
    asha = account_service.create_account("Asha", "9876543210", "hash")["patient_id"]
    for patient_id, hour in ((1, 10), (asha, 11)):
        db.execute(
            """
            INSERT INTO appointments (patient_id, doctor_id, start_time, end_time)
            VALUES (%s, 1, make_timestamptz(2030, 1, 1, %s, 0, 0),
                    make_timestamptz(2030, 1, 1, %s, 15, 0))
            """,
            (patient_id, hour, hour),
        )
    own = booking_service.get_patient_appointments(asha)
    assert [a["patient_phone"] for a in own] == ["9876543210"]
    assert len(booking_service.get_all_appointments()) == 2
    logins = {
        p["full_name"]: p["has_login"] for p in booking_service.get_all_patients()
    }
    assert logins == {"Known": False, "Asha": True}
