
CREATE TABLE patients (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(20) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE doctors (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    specialty VARCHAR(100),
    appointment_duration_minutes INTEGER NOT NULL DEFAULT 15
        CHECK (appointment_duration_minutes > 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE appointments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES patients(id),
    doctor_id BIGINT NOT NULL REFERENCES doctors(id),

    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,

    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN (
            'pending',
            'confirmed',
            'cancelled',
            'completed'
        )),

    google_calendar_event_id VARCHAR(255) UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (end_time > start_time)
);

CREATE INDEX idx_appointments_doctor_time
    ON appointments (doctor_id, start_time, end_time);

CREATE INDEX idx_appointments_patient
    ON appointments (patient_id);

CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE appointments
ADD CONSTRAINT no_overlapping_active_appointments
EXCLUDE USING gist (
    doctor_id WITH =,
    tstzrange(start_time, end_time, '[)') WITH &&
)
WHERE (status IN ('pending', 'confirmed'));

-- Online logins for patients. Safe to run more than once.
CREATE TABLE IF NOT EXISTS patient_accounts (
    patient_id BIGINT PRIMARY KEY REFERENCES patients(id),
    -- Empty until the patient sets a password.
    password_hash TEXT,
    -- One-time code from clinic staff, for existing patients and lost passwords.
    login_code_hash TEXT,
    login_code_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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
