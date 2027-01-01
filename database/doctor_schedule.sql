-- Doctors' weekly hours and days off. Safe to run more than once.
DO $$
BEGIN
    IF to_regclass('public.doctor_hours') IS NULL THEN
        -- One row per sitting, so a lunch break is a gap between two rows.
        CREATE TABLE doctor_hours (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            doctor_id BIGINT NOT NULL REFERENCES doctors(id),
            weekday SMALLINT NOT NULL CHECK (weekday BETWEEN 1 AND 7), -- 1 is Monday
            opens TIME NOT NULL,
            closes TIME NOT NULL,
            CHECK (closes > opens),
            UNIQUE (doctor_id, weekday, opens)
        );

        -- Only when the table is new: Monday to Saturday, 9 to 12 and 1 to 7.
        INSERT INTO doctor_hours (doctor_id, weekday, opens, closes)
        SELECT d.id, w.weekday, s.opens, s.closes
        FROM doctors d
        CROSS JOIN generate_series(1, 6) AS w(weekday)
        CROSS JOIN (VALUES (TIME '09:00', TIME '12:00'),
                           (TIME '13:00', TIME '19:00')) AS s(opens, closes);
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS doctor_leave (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    doctor_id BIGINT NOT NULL REFERENCES doctors(id),
    first_day DATE NOT NULL,
    last_day DATE NOT NULL,
    CHECK (last_day >= first_day),
    UNIQUE (doctor_id, first_day, last_day)
);
