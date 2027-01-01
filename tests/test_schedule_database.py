"""Working hours, days off and free slots, on a throwaway database."""

from datetime import date, datetime, time, timedelta

import pytest

from services import booking_service, schedule_service
from services.db import INDIA_TZ

MONDAY = date(2030, 1, 7)
SUNDAY = MONDAY - timedelta(days=1)
WEEK = [
    (weekday, *sitting)
    for weekday in range(1, 7)
    for sitting in ((time(9), time(12)), (time(13), time(19)))
]


def at(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute), INDIA_TZ)


def book(start):
    return booking_service.book_appointment("Known", "9000000001", 1, start)


@pytest.fixture
def clinic(db, monkeypatch):
    events = iter(range(100))
    monkeypatch.setattr(
        booking_service,
        "create_calendar_event",
        lambda **_: {"event_id": f"event-{next(events)}"},
    )
    monkeypatch.setattr(booking_service, "update_calendar_event", lambda **_: None)
    assert schedule_service.set_hours(1, WEEK)["success"]
    return db


def test_a_day_is_split_into_15_minute_slots(clinic):
    (sunday, monday) = schedule_service.get_slots(1, SUNDAY, 2)
    assert (sunday["closed"], sunday["free"]) == ("day off", [])
    assert monday["closed"] is None
    # 3 hours before lunch and 6 after it, 4 slots an hour.
    assert len(monday["free"]) == 36
    assert monday["free"][11:13] == [
        at(MONDAY, 11, 45).isoformat(),
        at(MONDAY, 13).isoformat(),
    ]
    assert monday["free"][-1] == at(MONDAY, 18, 45).isoformat()


@pytest.mark.parametrize(
    ("start", "reason"),
    [
        (at(MONDAY, 3), "not available at that time"),
        (at(MONDAY, 12), "not available at that time"),
        (at(MONDAY, 19), "not available at that time"),
        (at(MONDAY, 11, 50), "not available at that time"),
        (at(MONDAY, 10, 7), "10:00 AM"),
        (at(SUNDAY, 10), "Sunday"),
    ],
)
def test_closed_times_are_refused_everywhere(clinic, start, reason):
    assert reason in booking_service.check_appointment_availability(1, start)["message"]
    assert reason in book(start)["message"]
    booked = book(at(MONDAY, 10))
    moved = booking_service.reschedule_appointment(
        booked["appointment_id"], "9000000001", start
    )
    assert not moved["success"]
    assert reason in moved["message"]


def test_booked_slots_are_not_free(clinic):
    booked = book(at(MONDAY, 10, 15))
    assert booked["success"]
    taken = at(MONDAY, 10, 15).isoformat()
    assert taken not in schedule_service.get_slots(1, MONDAY)[0]["free"]
    own = schedule_service.get_slots(1, MONDAY, 1, booked["appointment_id"])
    assert taken in own[0]["free"]
    # The slots on either side stay bookable.
    assert book(at(MONDAY, 10))["success"]
    assert book(at(MONDAY, 10, 30))["success"]


def test_leave_blocks_new_bookings_and_flags_old_ones(clinic):
    booked = book(at(MONDAY, 10))["appointment_id"]
    book(at(MONDAY + timedelta(days=3), 10))
    assert schedule_service.get_schedule()["conflicts"] == []

    tuesday = MONDAY + timedelta(days=1)
    assert schedule_service.add_leave(None, MONDAY, tuesday)["success"]
    assert not schedule_service.add_leave(1, MONDAY, tuesday)["success"]
    assert "on leave" in book(at(tuesday, 10))["message"]
    assert [d["closed"] for d in schedule_service.get_slots(1, MONDAY, 3)] == [
        "leave",
        "leave",
        None,
    ]
    schedule = schedule_service.get_schedule()
    assert schedule["conflicts"] == [booked]
    status = clinic.execute(
        "SELECT status FROM appointments WHERE id = %s", (booked,)
    ).fetchone()
    assert status == ("confirmed",)

    schedule_service.remove_leave(schedule["leave"][0]["id"])
    assert book(at(tuesday, 10))["success"]


def test_changing_hours_flags_bookings_outside_them(clinic):
    booked = book(at(MONDAY, 18, 45))["appointment_id"]
    assert schedule_service.get_schedule()["conflicts"] == []
    schedule_service.set_hours(1, [(1, time(9), time(18, 50))])
    assert schedule_service.get_schedule()["conflicts"] == [booked]


@pytest.mark.parametrize(
    "sittings",
    [
        [(1, time(12), time(9))],
        [(1, time(9), time(9))],
        [(1, time(9), time(13)), (1, time(12), time(17))],
    ],
)
def test_bad_hours_change_nothing(clinic, sittings):
    before = schedule_service.get_schedule()
    assert not schedule_service.set_hours(1, sittings)["success"]
    assert schedule_service.get_schedule() == before


def test_doctors_list_their_hours(clinic):
    (doctor,) = booking_service.get_available_doctors()
    assert doctor["hours"] == (
        "Monday to Saturday, 9:00 AM to 12:00 PM and 1:00 PM to 7:00 PM"
    )
