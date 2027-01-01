"""When each doctor sees patients: weekly hours, days off and free slots."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

import psycopg

from services.db import INDIA_TZ, get_database_url

WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
MAX_SITTINGS_PER_DAY = 4
Sittings = list[tuple[time, time]]


def format_time(value: time | datetime) -> str:
    return f"{value.hour % 12 or 12}:{value:%M} {'AM' if value.hour < 12 else 'PM'}"


def format_sittings(sittings: Sittings) -> str:
    return " and ".join(f"{format_time(o)} to {format_time(c)}" for o, c in sittings)


def describe_week(week: dict[int, Sittings]) -> str:
    """Say a week's hours briefly, joining neighbouring days that match."""
    groups: list[list] = []
    for weekday in range(1, 8):
        sittings = week.get(weekday)
        if not sittings:
            continue
        if groups and groups[-1][1] == weekday - 1 and groups[-1][2] == sittings:
            groups[-1][1] = weekday
        else:
            groups.append([weekday, weekday, sittings])
    parts = []
    for first, last, sittings in groups:
        days = WEEKDAYS[first - 1]
        if last > first:
            days += f" to {WEEKDAYS[last - 1]}"
        parts.append(f"{days}, {format_sittings(sittings)}")
    return "; ".join(parts) or "No working hours set"


def _load_hours(cur, doctor_id: int | None = None) -> dict[int, dict[int, Sittings]]:
    """Return {doctor_id: {weekday: sittings}}."""
    cur.execute(
        """
        SELECT doctor_id, weekday, opens, closes
        FROM doctor_hours
        WHERE %(doctor)s::bigint IS NULL OR doctor_id = %(doctor)s
        ORDER BY doctor_id, weekday, opens
        """,
        {"doctor": doctor_id},
    )
    hours: dict = defaultdict(lambda: defaultdict(list))
    for doctor, weekday, opens, closes in cur.fetchall():
        hours[doctor][weekday].append((opens, closes))
    return hours


def describe_hours(cur) -> dict[int, str]:
    """Return each doctor's weekly hours in words."""
    return {doctor: describe_week(week) for doctor, week in _load_hours(cur).items()}


def _on_leave(cur, doctor_id: int, day: date) -> bool:
    cur.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM doctor_leave
            WHERE doctor_id = %s AND %s BETWEEN first_day AND last_day
        )
        """,
        (doctor_id, day),
    )
    return cur.fetchone()[0]


def why_closed(
    cur, doctor_id: int, start_time: datetime, duration_minutes: int
) -> str | None:
    """Explain why a time cannot be booked, or return None if it can."""
    local = start_time.astimezone(INDIA_TZ)
    day = local.date()
    if _on_leave(cur, doctor_id, day):
        return f"The doctor is on leave on {day:%A, %d %B}. Please choose another day."

    week = _load_hours(cur, doctor_id).get(doctor_id, {})
    sittings = week.get(day.isoweekday())
    if not sittings:
        return (
            f"The doctor does not see patients on {day:%A}s. "
            f"Working hours: {describe_week(week)}."
        )

    length = timedelta(minutes=duration_minutes)
    for opens, closes in sittings:
        first = datetime.combine(day, opens, INDIA_TZ)
        last_end = datetime.combine(day, closes, INDIA_TZ)
        if first <= local and local + length <= last_end:
            # Keep bookings on the slot grid, so none blocks two slots.
            extra = (local - first) % length
            if not extra:
                return None
            return (
                f"Appointments start every {duration_minutes} minutes. "
                f"The nearest earlier time is {format_time(local - extra)}."
            )
    return (
        f"The doctor is not available at that time. On {day:%A}s they see patients "
        f"{format_sittings(sittings)}, and appointments take {duration_minutes} minutes."
    )


def get_slots(
    doctor_id: int,
    first_day: date,
    days: int = 1,
    exclude_appointment_id: int | None = None,
) -> list[dict]:
    """List each day's free start times. `closed` says why a day has no hours."""
    last_day = first_day + timedelta(days=days - 1)
    now = datetime.now(INDIA_TZ)

    with psycopg.connect(get_database_url()) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT appointment_duration_minutes FROM doctors "
            "WHERE id = %s AND is_active = TRUE",
            (doctor_id,),
        )
        doctor = cur.fetchone()
        if doctor is None:
            return []
        length = timedelta(minutes=doctor[0])
        week = _load_hours(cur, doctor_id).get(doctor_id, {})
        cur.execute(
            """
            SELECT first_day, last_day FROM doctor_leave
            WHERE doctor_id = %s AND first_day <= %s AND last_day >= %s
            """,
            (doctor_id, last_day, first_day),
        )
        leave = cur.fetchall()
        cur.execute(
            """
            SELECT start_time, end_time FROM appointments
            WHERE doctor_id = %s
              AND status IN ('pending', 'confirmed')
              AND start_time < %s AND end_time > %s
              AND id IS DISTINCT FROM %s
            """,
            (
                doctor_id,
                datetime.combine(last_day + timedelta(days=1), time(), INDIA_TZ),
                datetime.combine(first_day, time(), INDIA_TZ),
                exclude_appointment_id,
            ),
        )
        booked = cur.fetchall()

    result = []
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        sittings = week.get(day.isoweekday(), [])
        closed = None
        if any(first <= day <= last for first, last in leave):
            closed = "leave"
        elif not sittings:
            closed = "day off"
        free = []
        for opens, closes in [] if closed else sittings:
            start = datetime.combine(day, opens, INDIA_TZ)
            while start + length <= datetime.combine(day, closes, INDIA_TZ):
                end = start + length
                if start > now and not any(s < end and e > start for s, e in booked):
                    free.append(start.isoformat())
                start = end
        result.append({"day": day.isoformat(), "closed": closed, "free": free})
    return result


def get_schedule() -> dict:
    """Everything staff need to manage hours and days off."""
    today = datetime.now(INDIA_TZ).date()
    with psycopg.connect(get_database_url()) as conn, conn.cursor() as cur:
        hours = _load_hours(cur)
        cur.execute(
            """
            SELECT id, doctor_id, first_day, last_day FROM doctor_leave
            WHERE last_day >= %s ORDER BY first_day, doctor_id
            """,
            (today,),
        )
        leave = cur.fetchall()
        # Bookings made before the hours changed or the leave was added.
        cur.execute(
            """
            SELECT a.id
            FROM appointments a
            CROSS JOIN LATERAL (
                SELECT a.start_time AT TIME ZONE 'Asia/Kolkata' AS starts,
                       a.end_time AT TIME ZONE 'Asia/Kolkata' AS ends
            ) AS t
            WHERE a.status = 'confirmed' AND a.start_time > NOW()
              AND (
                EXISTS (
                    SELECT 1 FROM doctor_leave l
                    WHERE l.doctor_id = a.doctor_id
                      AND t.starts::date BETWEEN l.first_day AND l.last_day
                )
                OR NOT EXISTS (
                    SELECT 1 FROM doctor_hours h
                    WHERE h.doctor_id = a.doctor_id
                      AND h.weekday = EXTRACT(ISODOW FROM t.starts)
                      AND t.starts >= t.starts::date + h.opens
                      AND t.ends <= t.starts::date + h.closes
                )
              )
            ORDER BY a.start_time
            """
        )
        conflicts = [row[0] for row in cur.fetchall()]

    return {
        "hours": [
            {
                "doctor_id": doctor,
                "weekday": weekday,
                "opens": f"{opens:%H:%M}",
                "closes": f"{closes:%H:%M}",
            }
            for doctor, week in hours.items()
            for weekday, sittings in week.items()
            for opens, closes in sittings
        ],
        "leave": [
            {
                "id": row[0],
                "doctor_id": row[1],
                "first_day": row[2].isoformat(),
                "last_day": row[3].isoformat(),
            }
            for row in leave
        ],
        "conflicts": conflicts,
    }


def set_hours(doctor_id: int, sittings: list[tuple[int, time, time]]) -> dict:
    """Replace a doctor's whole week. Existing bookings are left alone."""
    by_day: dict[int, Sittings] = defaultdict(list)
    for weekday, opens, closes in sorted(sittings):
        name = WEEKDAYS[weekday - 1]
        if closes <= opens:
            return {
                "success": False,
                "message": f"{name}: the closing time must be after the opening time.",
            }
        if by_day[weekday] and opens < by_day[weekday][-1][1]:
            return {"success": False, "message": f"{name}: these times overlap."}
        by_day[weekday].append((opens, closes))
        if len(by_day[weekday]) > MAX_SITTINGS_PER_DAY:
            return {"success": False, "message": f"{name}: too many separate times."}

    with psycopg.connect(get_database_url()) as conn, conn.cursor() as cur:
        # Locking the doctor keeps two saves from mixing their hours.
        cur.execute("SELECT 1 FROM doctors WHERE id = %s FOR UPDATE", (doctor_id,))
        if cur.fetchone() is None:
            return {"success": False, "message": "Doctor not found."}
        cur.execute("DELETE FROM doctor_hours WHERE doctor_id = %s", (doctor_id,))
        cur.executemany(
            "INSERT INTO doctor_hours (doctor_id, weekday, opens, closes) "
            "VALUES (%s, %s, %s, %s)",
            [(doctor_id, *sitting) for sitting in sittings],
        )
    return {"success": True}


def add_leave(doctor_id: int | None, first_day: date, last_day: date) -> dict:
    """Add days off for one doctor, or for every active doctor when it is None."""
    if last_day < first_day:
        return {
            "success": False,
            "message": "The last day must be on or after the first day.",
        }
    if last_day < datetime.now(INDIA_TZ).date():
        return {"success": False, "message": "These days have already passed."}
    with psycopg.connect(get_database_url()) as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO doctor_leave (doctor_id, first_day, last_day)
            SELECT id, %(first)s, %(last)s FROM doctors
            WHERE id = %(doctor)s OR (%(doctor)s::bigint IS NULL AND is_active)
            ON CONFLICT DO NOTHING
            """,
            {"doctor": doctor_id, "first": first_day, "last": last_day},
        )
        if cur.rowcount == 0:
            return {"success": False, "message": "This time off is already added."}
    return {"success": True}


def remove_leave(leave_id: int) -> dict:
    with psycopg.connect(get_database_url()) as conn:
        conn.execute("DELETE FROM doctor_leave WHERE id = %s", (leave_id,))
    return {"success": True}
