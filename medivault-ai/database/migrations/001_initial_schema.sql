-- ============================================================================
-- MediVault AI - PostgreSQL / Supabase Initial Schema Migration (001)
-- Includes relational constraints, indexes, and Row-Level Security (RLS)
-- Designed with India DPDP Act 2023 privacy-by-design principles.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Users
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'patient' CHECK (role IN ('patient', 'admin')),
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    email_verification_token TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. User Profiles
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL DEFAULT '',
    date_of_birth DATE,
    biological_sex TEXT DEFAULT '',
    blood_group TEXT DEFAULT '',
    height_cm DOUBLE PRECISION,
    weight_kg DOUBLE PRECISION,
    emergency_contact_name TEXT DEFAULT '',
    emergency_contact_phone TEXT DEFAULT '',
    preferred_language TEXT NOT NULL DEFAULT 'en',
    city TEXT DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. User Consents (DPDP explicit consent management)
CREATE TABLE IF NOT EXISTS user_consents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type TEXT NOT NULL CHECK (consent_type IN (
        'health_data_storage',
        'ai_history_access',
        'ocr_processing',
        'doctor_sharing'
    )),
    granted BOOLEAN NOT NULL DEFAULT FALSE,
    version TEXT NOT NULL DEFAULT '1.0',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, consent_type)
);

-- 4. Medical Documents (Vault)
CREATE TABLE IF NOT EXISTS medical_documents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN (
        'prescription', 'blood_report', 'urine_report', 'xray', 'mri',
        'ct_scan', 'medical_certificate', 'discharge_summary', 'vaccination', 'other'
    )),
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    sha256_hash TEXT NOT NULL,
    document_date DATE,
    hospital_or_doctor TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    processing_status TEXT NOT NULL DEFAULT 'uploaded' CHECK (
        processing_status IN ('uploaded', 'processing', 'extracted', 'confirmed', 'needs_review', 'failed')
    ),
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_medical_documents_user ON medical_documents(user_id, document_date DESC);

-- 5. Extracted Report Data (Separated from original uploaded document)
CREATE TABLE IF NOT EXISTS extracted_report_data (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES medical_documents(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    raw_ocr_text TEXT NOT NULL DEFAULT '',
    detected_document_type TEXT DEFAULT '',
    ocr_quality TEXT NOT NULL DEFAULT 'good' CHECK (ocr_quality IN ('good', 'low', 'manual_review_required')),
    extracted_measurements_json TEXT NOT NULL DEFAULT '[]',
    ai_summary TEXT DEFAULT '',
    simple_explanation TEXT DEFAULT '',
    flagged_values_json TEXT NOT NULL DEFAULT '[]',
    analysis_mode TEXT NOT NULL DEFAULT 'demo_offline',
    user_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    confirmed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_extracted_report_doc ON extracted_report_data(document_id, user_id);

-- 6. Medical Conditions
CREATE TABLE IF NOT EXISTS medical_conditions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    condition_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'resolved', 'monitoring')),
    diagnosed_date DATE,
    diagnosing_doctor TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Allergies
CREATE TABLE IF NOT EXISTS allergies (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    allergen TEXT NOT NULL,
    reaction TEXT DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'moderate' CHECK (severity IN ('mild', 'moderate', 'severe')),
    notes TEXT DEFAULT '',
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Vaccinations
CREATE TABLE IF NOT EXISTS vaccinations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    vaccine_name TEXT NOT NULL,
    dose_number TEXT DEFAULT '',
    date_administered DATE,
    provider TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Doctor Consultations
CREATE TABLE IF NOT EXISTS doctor_consultations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_name TEXT NOT NULL,
    specialty TEXT DEFAULT '',
    hospital_or_clinic TEXT DEFAULT '',
    consultation_date DATE NOT NULL,
    reason TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    follow_up_date DATE,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Medical Timeline
CREATE TABLE IF NOT EXISTS medical_timeline (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_date DATE NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN (
        'illness', 'condition', 'consultation', 'prescription', 'test', 'hospital_visit', 'treatment', 'recovery'
    )),
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    doctor_or_facility TEXT DEFAULT '',
    recovery_notes TEXT DEFAULT '',
    linked_document_id TEXT REFERENCES medical_documents(id) ON DELETE SET NULL,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_timeline_user_date ON medical_timeline(user_id, event_date DESC);

-- 11. Medication Records
CREATE TABLE IF NOT EXISTS medication_records (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    medicine_name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    frequency TEXT NOT NULL,
    schedule_times_json TEXT NOT NULL DEFAULT '["08:00"]',
    start_date DATE NOT NULL,
    end_date DATE,
    prescribing_doctor TEXT DEFAULT '',
    instructions TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'paused')),
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Medication Reminders
CREATE TABLE IF NOT EXISTS medication_reminders (
    id TEXT PRIMARY KEY,
    medication_id TEXT NOT NULL REFERENCES medication_records(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scheduled_for TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'taken', 'missed', 'skipped')),
    acted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_reminders_user ON medication_reminders(user_id, scheduled_for DESC);

-- 13. Medical Measurements (Health Analytics)
CREATE TABLE IF NOT EXISTS medical_measurements (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    measurement_type TEXT NOT NULL,
    value_numeric DOUBLE PRECISION NOT NULL,
    secondary_value_numeric DOUBLE PRECISION,
    unit TEXT NOT NULL,
    measured_at TIMESTAMPTZ NOT NULL,
    notes TEXT DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'confirmed_extraction')),
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_measurements_user_type ON medical_measurements(user_id, measurement_type, measured_at DESC);

-- 14. AI Conversations
CREATE TABLE IF NOT EXISTS ai_conversations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'Health Consultation',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. AI Messages
CREATE TABLE IF NOT EXISTS ai_messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES ai_conversations(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    structured_response_json TEXT,
    retrieved_records_json TEXT NOT NULL DEFAULT '[]',
    emergency_flagged BOOLEAN NOT NULL DEFAULT FALSE,
    analysis_mode TEXT DEFAULT 'demo_offline',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. Document Shares (Doctor Record Sharing)
CREATE TABLE IF NOT EXISTS document_shares (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    share_token TEXT UNIQUE NOT NULL,
    access_code_hash TEXT NOT NULL,
    recipient_label TEXT DEFAULT 'Consulting Doctor',
    document_ids_json TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked BOOLEAN NOT NULL DEFAULT FALSE,
    revoked_at TIMESTAMPTZ,
    access_count INTEGER NOT NULL DEFAULT 0,
    last_accessed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_shares_token ON document_shares(share_token);

-- 17. Audit Logs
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
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);

-- 18. Password Reset Tokens
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL,
    used BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. Revoked JWT Tokens (Secure Logout)
CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti TEXT PRIMARY KEY,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- PostgreSQL / Supabase Row-Level Security (RLS) Policies
-- Ensures database-level tenant isolation (users only see their own rows).
-- ============================================================================
ALTER TABLE user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_consents ENABLE ROW LEVEL SECURITY;
ALTER TABLE medical_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE extracted_report_data ENABLE ROW LEVEL SECURITY;
ALTER TABLE medical_conditions ENABLE ROW LEVEL SECURITY;
ALTER TABLE allergies ENABLE ROW LEVEL SECURITY;
ALTER TABLE vaccinations ENABLE ROW LEVEL SECURITY;
ALTER TABLE doctor_consultations ENABLE ROW LEVEL SECURITY;
ALTER TABLE medical_timeline ENABLE ROW LEVEL SECURITY;
ALTER TABLE medication_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE medication_reminders ENABLE ROW LEVEL SECURITY;
ALTER TABLE medical_measurements ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_shares ENABLE ROW LEVEL SECURITY;

-- Example policy template (using app.current_user_id session setting or auth.uid() in Supabase):
CREATE POLICY user_isolation_medical_documents ON medical_documents
    USING (user_id = current_setting('app.current_user_id', true));
CREATE POLICY user_isolation_extracted_report_data ON extracted_report_data
    USING (user_id = current_setting('app.current_user_id', true));
CREATE POLICY user_isolation_medication_records ON medication_records
    USING (user_id = current_setting('app.current_user_id', true));
CREATE POLICY user_isolation_ai_messages ON ai_messages
    USING (user_id = current_setting('app.current_user_id', true));
