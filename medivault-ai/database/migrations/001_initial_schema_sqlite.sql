-- MediVault AI - SQLite Schema Migration (001) for zero-dependency local dev & QA
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'patient' CHECK (role IN ('patient', 'admin')),
    email_verified INTEGER NOT NULL DEFAULT 0,
    email_verification_token TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL DEFAULT '',
    date_of_birth TEXT DEFAULT '',
    biological_sex TEXT DEFAULT '',
    blood_group TEXT DEFAULT '',
    height_cm REAL,
    weight_kg REAL,
    emergency_contact_name TEXT DEFAULT '',
    emergency_contact_phone TEXT DEFAULT '',
    preferred_language TEXT NOT NULL DEFAULT 'en',
    city TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_consents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type TEXT NOT NULL,
    granted INTEGER NOT NULL DEFAULT 0,
    version TEXT NOT NULL DEFAULT '1.0',
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, consent_type)
);

CREATE TABLE IF NOT EXISTS medical_documents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256_hash TEXT NOT NULL,
    document_date TEXT DEFAULT '',
    hospital_or_doctor TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    processing_status TEXT NOT NULL DEFAULT 'uploaded',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_medical_documents_user ON medical_documents(user_id, document_date DESC);

CREATE TABLE IF NOT EXISTS extracted_report_data (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES medical_documents(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    raw_ocr_text TEXT NOT NULL DEFAULT '',
    detected_document_type TEXT DEFAULT '',
    ocr_quality TEXT NOT NULL DEFAULT 'good',
    extracted_measurements_json TEXT NOT NULL DEFAULT '[]',
    ai_summary TEXT DEFAULT '',
    simple_explanation TEXT DEFAULT '',
    flagged_values_json TEXT NOT NULL DEFAULT '[]',
    analysis_mode TEXT NOT NULL DEFAULT 'demo_offline',
    user_confirmed INTEGER NOT NULL DEFAULT 0,
    confirmed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_extracted_report_doc ON extracted_report_data(document_id, user_id);

CREATE TABLE IF NOT EXISTS medical_conditions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    condition_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    diagnosed_date TEXT DEFAULT '',
    diagnosing_doctor TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS allergies (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    allergen TEXT NOT NULL,
    reaction TEXT DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'moderate',
    notes TEXT DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vaccinations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    vaccine_name TEXT NOT NULL,
    dose_number TEXT DEFAULT '',
    date_administered TEXT DEFAULT '',
    provider TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doctor_consultations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_name TEXT NOT NULL,
    specialty TEXT DEFAULT '',
    hospital_or_clinic TEXT DEFAULT '',
    consultation_date TEXT NOT NULL,
    reason TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    follow_up_date TEXT DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medical_timeline (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_date TEXT NOT NULL,
    event_type TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    doctor_or_facility TEXT DEFAULT '',
    recovery_notes TEXT DEFAULT '',
    linked_document_id TEXT REFERENCES medical_documents(id) ON DELETE SET NULL,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_timeline_user_date ON medical_timeline(user_id, event_date DESC);

CREATE TABLE IF NOT EXISTS medication_records (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    medicine_name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    frequency TEXT NOT NULL,
    schedule_times_json TEXT NOT NULL DEFAULT '["08:00"]',
    start_date TEXT NOT NULL,
    end_date TEXT DEFAULT '',
    prescribing_doctor TEXT DEFAULT '',
    instructions TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medication_reminders (
    id TEXT PRIMARY KEY,
    medication_id TEXT NOT NULL REFERENCES medication_records(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scheduled_for TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    acted_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reminders_user ON medication_reminders(user_id, scheduled_for DESC);

CREATE TABLE IF NOT EXISTS medical_measurements (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    measurement_type TEXT NOT NULL,
    value_numeric REAL NOT NULL,
    secondary_value_numeric REAL,
    unit TEXT NOT NULL,
    measured_at TEXT NOT NULL,
    notes TEXT DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_measurements_user_type ON medical_measurements(user_id, measurement_type, measured_at DESC);

CREATE TABLE IF NOT EXISTS ai_conversations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'Health Consultation',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES ai_conversations(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    structured_response_json TEXT,
    retrieved_records_json TEXT NOT NULL DEFAULT '[]',
    emergency_flagged INTEGER NOT NULL DEFAULT 0,
    analysis_mode TEXT DEFAULT 'demo_offline',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_shares (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    share_token TEXT UNIQUE NOT NULL,
    access_code_hash TEXT NOT NULL,
    recipient_label TEXT DEFAULT 'Consulting Doctor',
    document_ids_json TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    revoked_at TEXT,
    access_count INTEGER NOT NULL DEFAULT 0,
    last_accessed_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_shares_token ON document_shares(share_token);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    actor_role TEXT NOT NULL DEFAULT 'patient',
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'success',
    ip_address TEXT DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti TEXT PRIMARY KEY,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
