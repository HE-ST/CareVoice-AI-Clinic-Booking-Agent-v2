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
