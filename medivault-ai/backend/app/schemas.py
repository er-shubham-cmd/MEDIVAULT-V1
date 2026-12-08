"""Pydantic v2 request and response validation schemas for MediVault AI."""
from __future__ import annotations

import re
from typing import Any, Literal
from pydantic import BaseModel, Field, validator

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

DocumentCategory = Literal[
    "prescription",
    "blood_report",
    "urine_report",
    "xray",
    "mri",
    "ct_scan",
    "medical_certificate",
    "discharge_summary",
    "vaccination",
    "other",
]

TimelineEventType = Literal[
    "illness",
    "condition",
    "consultation",
    "prescription",
    "test",
    "hospital_visit",
    "treatment",
    "recovery",
]

ConsentType = Literal[
    "health_data_storage",
    "ai_history_access",
    "ocr_processing",
    "doctor_sharing",
]


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=120)
    consent_health_data_storage: bool = True
    consent_ai_history_access: bool = False
    consent_ocr_processing: bool = True
    consent_doctor_sharing: bool = True

    @validator("email")
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned


class LoginRequest(BaseModel):
    email: str
    password: str

    @validator("email")
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ForgotPasswordRequest(BaseModel):
    email: str

    @validator("email")
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    date_of_birth: str | None = Field(default=None, max_length=20)
    biological_sex: str | None = Field(default=None, max_length=30)
    blood_group: str | None = Field(default=None, max_length=10)
    height_cm: float | None = Field(default=None, ge=30, le=300)
    weight_kg: float | None = Field(default=None, ge=1, le=500)
    emergency_contact_name: str | None = Field(default=None, max_length=120)
    emergency_contact_phone: str | None = Field(default=None, max_length=30)
    preferred_language: str | None = Field(default=None, max_length=10)
    city: str | None = Field(default=None, max_length=80)


class ConsentUpdateRequest(BaseModel):
    consent_type: ConsentType
    granted: bool


class ConditionCreate(BaseModel):
    condition_name: str = Field(..., min_length=1, max_length=160)
    status: Literal["active", "resolved", "monitoring"] = "active"
    diagnosed_date: str = ""
    diagnosing_doctor: str = ""
    notes: str = ""


class AllergyCreate(BaseModel):
    allergen: str = Field(..., min_length=1, max_length=160)
    reaction: str = ""
    severity: Literal["mild", "moderate", "severe"] = "moderate"
    notes: str = ""


class VaccinationCreate(BaseModel):
    vaccine_name: str = Field(..., min_length=1, max_length=160)
    dose_number: str = ""
    date_administered: str = ""
    provider: str = ""
    notes: str = ""


class ConsultationCreate(BaseModel):
    doctor_name: str = Field(..., min_length=1, max_length=120)
    specialty: str = ""
    hospital_or_clinic: str = ""
    consultation_date: str = Field(..., min_length=4, max_length=20)
    reason: str = ""
    summary: str = ""
    follow_up_date: str = ""


class ConfirmExtractionRequest(BaseModel):
    detected_document_type: str | None = None
    extracted_measurements: list[dict[str, Any]] = Field(default_factory=list)
    save_measurements_to_analytics: bool = True


class AssistantMessageRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1, max_length=4000)
    authorize_history_access: bool = True


class TimelineCreate(BaseModel):
    event_date: str = Field(..., min_length=4, max_length=20)
    event_type: TimelineEventType
    title: str = Field(..., min_length=1, max_length=180)
    description: str = ""
    doctor_or_facility: str = ""
    recovery_notes: str = ""
    linked_document_id: str | None = None


class TimelineUpdate(BaseModel):
    event_date: str | None = None
    event_type: TimelineEventType | None = None
    title: str | None = None
    description: str | None = None
    doctor_or_facility: str | None = None
    recovery_notes: str | None = None


class MedicationCreate(BaseModel):
    medicine_name: str = Field(..., min_length=1, max_length=160)
    dosage: str = Field(..., min_length=1, max_length=80)
    frequency: str = Field(..., min_length=1, max_length=80)
    schedule_times: list[str] = Field(default_factory=lambda: ["08:00"])
    start_date: str = Field(..., min_length=4, max_length=20)
    end_date: str = ""
    prescribing_doctor: str = ""
    instructions: str = ""


class MedicationStatusUpdate(BaseModel):
    status: Literal["active", "completed", "paused"]


class ReminderStatusUpdate(BaseModel):
    status: Literal["pending", "taken", "missed", "skipped"]


class MeasurementCreate(BaseModel):
    measurement_type: str = Field(..., min_length=1, max_length=60)
    value_numeric: float
    secondary_value_numeric: float | None = None
    unit: str = Field(..., min_length=1, max_length=30)
    measured_at: str = Field(..., min_length=4, max_length=40)
    notes: str = ""


class DocumentShareCreate(BaseModel):
    document_ids: list[str] = Field(..., min_items=1, max_items=25)
    recipient_label: str = Field(default="Consulting Doctor", max_length=120)
    expires_in_hours: int = Field(default=24, ge=1, le=720)


class ShareAccessVerifyRequest(BaseModel):
    access_code: str = Field(..., min_length=4, max_length=32)
