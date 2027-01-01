"""The voice agent must only manage the appointments its caller may see.

Full conversations are covered by the simulations in scenarios.yaml.
"""

import pytest

from src import agent

MINE = "9876543210"
OTHER = "9000000001"
WHEN = "2030-01-01T10:00:00+05:30"
PATIENT = agent.Caller("patient", "Asha Rao", MINE)
STAFF = agent.Caller("staff")


@pytest.fixture
def calls(monkeypatch):
    seen = []
    for name, result in {
        "get_upcoming_appointments": [],
        "book_appointment": {"success": True},
        "cancel_appointment": {"success": True},
        "reschedule_appointment": {"success": True},
    }.items():
        monkeypatch.setattr(
            agent, name, lambda *args, _r=result: seen.append(args) or _r
        )
    return seen


async def use_every_tool(caller, phone):
    assistant = agent.Assistant(caller)
    await assistant.find_my_appointments(None, phone)
    await assistant.cancel_my_appointment(None, 7, phone, True)
    await assistant.reschedule_my_appointment(None, 7, phone, WHEN, True)


async def test_patient_always_gets_their_own_number(calls):
    await use_every_tool(PATIENT, OTHER)
    await agent.Assistant(PATIENT).book_clinic_appointment(
        None, "Someone Else", OTHER, 1, WHEN
    )
    assert [args[0] for args in calls[:1]] == [MINE]
    assert [args[:2] for args in calls[1:3]] == [(7, MINE), (7, MINE)]
    assert calls[3][:2] == ("Asha Rao", MINE)


async def test_staff_can_act_for_any_patient(calls):
    await use_every_tool(STAFF, OTHER)
    assert [OTHER in args for args in calls] == [True, True, True]


async def test_unknown_callers_cannot_manage_appointments(calls):
    await use_every_tool(agent.Caller.from_attributes({}), OTHER)
    assert calls == []


def test_only_patients_get_their_details_in_the_prompt():
    assert MINE in agent.Assistant(PATIENT).instructions
    assert "clinic staff, acting" in agent.Assistant(STAFF).instructions


async def test_free_slots_point_to_the_next_open_day(monkeypatch):
    days = [
        {"day": "2030-01-06", "closed": "day off", "free": []},
        {"day": "2030-01-07", "closed": None, "free": ["2030-01-07T13:15:00+05:30"]},
    ]
    monkeypatch.setattr(agent, "get_slots", lambda *_: days)
    found = await agent.Assistant(PATIENT).find_free_slots(None, 1, "2030-01-06")
    assert found["free_times"] == []
    assert "day off" in found["message"]
    assert found["next_free_day"] == {
        "date": "Monday, 07 January 2030",
        "free_times": ["1:15 PM"],
    }
    past = await agent.Assistant(PATIENT).find_free_slots(None, 1, "2020-01-06")
    assert past["message"] == "That date has passed."


def test_phone_numbers_must_use_plain_digits():
    assert agent.is_valid_indian_mobile(MINE)
    for bad in ("९८७६५४३२१०", "98765४३२११", "987654321", "1876543210"):
        assert not agent.is_valid_indian_mobile(bad)


async def test_phone_digits_are_counted_by_code():
    check = agent.Assistant(STAFF).check_phone_number
    assert (await check(None, "9823 456 789"))["valid"]
    assert "Only 7 digits" in (await check(None, "9823456"))["message"]
    assert "too many" in (await check(None, "98234567890"))["message"]
    assert "Must start" in (await check(None, "1234567890"))["message"]


@pytest.mark.parametrize(
    ("lines", "language"),
    [
        ([], "Hinglish"),
        (["Hello,"], "Hinglish"),
        (["What times are free on Monday?"], "English"),
        (["What times are free on Monday?", "Yes please."], "English"),
        (["What times are free on Monday?", "हिंदी में बात कीजिए"], "Hinglish"),
        (["Doctor से appointment book करना है"], "Hinglish"),
    ],
)
def test_reply_language_follows_the_caller(lines, language):
    assert agent.reply_language(lines) == language


def test_dates_carry_their_weekday():
    assert (
        agent.describe_moment("2026-12-28T04:30:00+00:00")
        == "Monday, 28 December 2026, 10:00 AM"
    )
    assert "Monday 28 December 2026" in agent.upcoming_dates(agent.date(2026, 12, 25))
