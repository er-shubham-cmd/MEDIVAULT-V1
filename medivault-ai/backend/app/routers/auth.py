"""Authentication, User Profile, DPDP Consents, Data Export, and Account Deletion."""
from __future__ import annotations

import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .. import config
from ..database import get_db, row_to_dict, utcnow_iso, write_audit_log
from ..schemas import (
    ConsentUpdateRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from ..security import (
    create_access_token,
    get_client_ip,
    get_current_user,
    hash_password,
    revoke_token,
    sha256_text,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Privacy"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request) -> dict[str, Any]:
    now = utcnow_iso()
    user_id = str(uuid.uuid4())
    verify_token = secrets.token_urlsafe(24)

    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (payload.email,)).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        conn.execute(
            """
            INSERT INTO users (id, email, password_hash, role, email_verified, email_verification_token, is_active, created_at, updated_at)
            VALUES (?, ?, ?, 'patient', 0, ?, 1, ?, ?)
            """,
            (user_id, payload.email, hash_password(payload.password), sha256_text(verify_token), now, now),
        )
        conn.execute(
            """
            INSERT INTO user_profiles (user_id, full_name, updated_at)
            VALUES (?, ?, ?)
            """,
            (user_id, payload.full_name.strip(), now),
        )

        consents = [
            ("health_data_storage", int(payload.consent_health_data_storage)),
            ("ai_history_access", int(payload.consent_ai_history_access)),
            ("ocr_processing", int(payload.consent_ocr_processing)),
            ("doctor_sharing", int(payload.consent_doctor_sharing)),
        ]
        for c_type, granted in consents:
            conn.execute(
                """
                INSERT INTO user_consents (id, user_id, consent_type, granted, version, updated_at)
                VALUES (?, ?, ?, ?, '1.0', ?)
                """,
                (str(uuid.uuid4()), user_id, c_type, granted, now),
            )

        write_audit_log(
            conn,
            user_id=user_id,
            actor_role="patient",
            action="user_registered",
            resource_type="user",
            resource_id=user_id,
            ip_address=get_client_ip(request),
        )

    token, _, exp = create_access_token(user_id, payload.email, "patient")
    resp: dict[str, Any] = {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": exp,
        "user": {
            "id": user_id,
            "email": payload.email,
            "role": "patient",
            "full_name": payload.full_name.strip(),
            "email_verified": False,
        },
    }
    if config.APP_ENV != "production":
        resp["dev_email_verification_token"] = verify_token
    return resp


@router.post("/login")
def login(payload: LoginRequest, request: Request) -> dict[str, Any]:
    with get_db() as conn:
        user = conn.execute(
            "SELECT id, email, password_hash, role, email_verified, is_active FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()

        if not user or not user["is_active"] or not verify_password(payload.password, user["password_hash"]):
            write_audit_log(
                conn,
                user_id=user["id"] if user else None,
                actor_role="anonymous",
                action="login_failed",
                resource_type="auth",
                status="failed",
                ip_address=get_client_ip(request),
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        profile = conn.execute("SELECT full_name FROM user_profiles WHERE user_id = ?", (user["id"],)).fetchone()
        write_audit_log(
            conn,
            user_id=user["id"],
            actor_role=user["role"],
            action="login_success",
            resource_type="auth",
            ip_address=get_client_ip(request),
        )

    token, _, exp = create_access_token(user["id"], user["email"], user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": exp,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "role": user["role"],
            "full_name": profile["full_name"] if profile else "",
            "email_verified": bool(user["email_verified"]),
        },
    }


@router.post("/logout")
def logout(request: Request, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    revoke_token(current_user["jti"], current_user["exp"])
    with get_db() as conn:
        write_audit_log(
            conn,
            user_id=current_user["id"],
            actor_role=current_user["role"],
            action="logout",
            resource_type="auth",
            ip_address=get_client_ip(request),
        )
    return {"status": "logged_out", "message": "Session securely terminated."}


@router.post("/verify-email")
def verify_email(token: str) -> dict[str, str]:
    token_hash = sha256_text(token)
    with get_db() as conn:
        user = conn.execute(
            "SELECT id FROM users WHERE email_verification_token = ?", (token_hash,)
        ).fetchone()
        if not user:
            raise HTTPException(status_code=400, detail="Invalid verification token.")
        conn.execute(
            "UPDATE users SET email_verified = 1, email_verification_token = NULL, updated_at = ? WHERE id = ?",
            (utcnow_iso(), user["id"]),
        )
    return {"status": "verified", "message": "Email verified successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request) -> dict[str, Any]:
    raw_token = secrets.token_urlsafe(24)
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    found = False

    with get_db() as conn:
        user = conn.execute("SELECT id FROM users WHERE email = ?", (payload.email,)).fetchone()
        if user:
            found = True
            conn.execute(
                """
                INSERT INTO password_reset_tokens (token_hash, user_id, expires_at, used, created_at)
                VALUES (?, ?, ?, 0, ?)
                """,
                (sha256_text(raw_token), user["id"], expires_at, utcnow_iso()),
            )
            write_audit_log(
                conn,
                user_id=user["id"],
                actor_role="patient",
                action="password_reset_requested",
                resource_type="auth",
                ip_address=get_client_ip(request),
            )

    resp: dict[str, Any] = {
        "message": "If an account exists for that email, a password reset link has been issued.",
    }
    if found and config.APP_ENV != "production":
        resp["dev_reset_token"] = raw_token
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request) -> dict[str, str]:
    token_hash = sha256_text(payload.token)
    now = utcnow_iso()
    with get_db() as conn:
        row = conn.execute(
            "SELECT user_id, expires_at, used FROM password_reset_tokens WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if not row or row["used"] or row["expires_at"] < now:
            raise HTTPException(status_code=400, detail="Reset token is invalid or expired.")

        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(payload.new_password), now, row["user_id"]),
        )
        conn.execute("UPDATE password_reset_tokens SET used = 1 WHERE token_hash = ?", (token_hash,))
        write_audit_log(
            conn,
            user_id=row["user_id"],
            actor_role="patient",
            action="password_reset_completed",
            resource_type="auth",
            ip_address=get_client_ip(request),
        )
    return {"status": "password_updated", "message": "Password has been reset successfully."}


@router.get("/me")
def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with get_db() as conn:
        profile = row_to_dict(
            conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (current_user["id"],)).fetchone()
        )
        consents = [
            {"consent_type": r["consent_type"], "granted": bool(r["granted"]), "updated_at": r["updated_at"]}
            for r in conn.execute(
                "SELECT consent_type, granted, updated_at FROM user_consents WHERE user_id = ?",
                (current_user["id"],),
            ).fetchall()
        ]
    return {
        "user": {
            "id": current_user["id"],
            "email": current_user["email"],
            "role": current_user["role"],
            "email_verified": current_user["email_verified"],
        },
        "profile": profile or {},
        "consents": consents,
    }


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    updates = {k: v for k, v in payload.dict(exclude_none=True).items()}
    if not updates:
        raise HTTPException(status_code=400, detail="No profile fields provided.")
    updates["updated_at"] = utcnow_iso()

    cols = ", ".join(f"{k} = ?" for k in updates.keys())
    vals = list(updates.values()) + [current_user["id"]]
    with get_db() as conn:
        conn.execute(f"UPDATE user_profiles SET {cols} WHERE user_id = ?", vals)
        profile = row_to_dict(
            conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (current_user["id"],)).fetchone()
        )
    return {"profile": profile}


@router.get("/consents")
def get_consents(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT consent_type, granted, version, updated_at FROM user_consents WHERE user_id = ?",
            (current_user["id"],),
        ).fetchall()
    return {
        "consents": [
            {
                "consent_type": r["consent_type"],
                "granted": bool(r["granted"]),
                "version": r["version"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]
    }


@router.put("/consents")
def update_consent(
    payload: ConsentUpdateRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    now = utcnow_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO user_consents (id, user_id, consent_type, granted, version, updated_at)
            VALUES (?, ?, ?, ?, '1.0', ?)
            ON CONFLICT(user_id, consent_type) DO UPDATE SET granted = excluded.granted, updated_at = excluded.updated_at
            """,
            (str(uuid.uuid4()), current_user["id"], payload.consent_type, int(payload.granted), now),
        )
        write_audit_log(
            conn,
            user_id=current_user["id"],
            actor_role=current_user["role"],
            action="consent_updated",
            resource_type="user_consent",
            resource_id=payload.consent_type,
            ip_address=get_client_ip(request),
            metadata={"granted": payload.granted},
        )
    return {"consent_type": payload.consent_type, "granted": payload.granted, "updated_at": now}


@router.get("/export-data")
def export_user_data(request: Request, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """DPDP Act 2023 User Data Portability Export (strictly authenticated user's own records)."""
    uid = current_user["id"]
    with get_db() as conn:
        export = {
            "exported_at": utcnow_iso(),
            "framework_note": "Personal health data export generated for the authenticated account holder.",
            "account": {"id": uid, "email": current_user["email"], "role": current_user["role"]},
            "profile": row_to_dict(conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (uid,)).fetchone()),
            "consents": [dict(r) for r in conn.execute("SELECT consent_type, granted, version, updated_at FROM user_consents WHERE user_id = ?", (uid,)).fetchall()],
            "medical_documents": [dict(r) for r in conn.execute("SELECT id, title, category, original_filename, mime_type, document_date, hospital_or_doctor, notes, tags_json, processing_status, created_at FROM medical_documents WHERE user_id = ?", (uid,)).fetchall()],
            "extracted_report_data": [dict(r) for r in conn.execute("SELECT id, document_id, detected_document_type, ocr_quality, extracted_measurements_json, ai_summary, simple_explanation, user_confirmed, created_at FROM extracted_report_data WHERE user_id = ?", (uid,)).fetchall()],
            "medical_conditions": [dict(r) for r in conn.execute("SELECT * FROM medical_conditions WHERE user_id = ?", (uid,)).fetchall()],
            "allergies": [dict(r) for r in conn.execute("SELECT * FROM allergies WHERE user_id = ?", (uid,)).fetchall()],
            "vaccinations": [dict(r) for r in conn.execute("SELECT * FROM vaccinations WHERE user_id = ?", (uid,)).fetchall()],
            "doctor_consultations": [dict(r) for r in conn.execute("SELECT * FROM doctor_consultations WHERE user_id = ?", (uid,)).fetchall()],
            "medical_timeline": [dict(r) for r in conn.execute("SELECT * FROM medical_timeline WHERE user_id = ?", (uid,)).fetchall()],
            "medication_records": [dict(r) for r in conn.execute("SELECT * FROM medication_records WHERE user_id = ?", (uid,)).fetchall()],
            "medical_measurements": [dict(r) for r in conn.execute("SELECT * FROM medical_measurements WHERE user_id = ?", (uid,)).fetchall()],
            "ai_conversations": [dict(r) for r in conn.execute("SELECT * FROM ai_conversations WHERE user_id = ?", (uid,)).fetchall()],
            "document_shares": [dict(r) for r in conn.execute("SELECT id, recipient_label, document_ids_json, expires_at, revoked, access_count, created_at FROM document_shares WHERE user_id = ?", (uid,)).fetchall()],
        }
        write_audit_log(
            conn,
            user_id=uid,
            actor_role=current_user["role"],
            action="user_data_exported",
            resource_type="account",
            resource_id=uid,
            ip_address=get_client_ip(request),
        )
    return export


@router.delete("/account")
def delete_account(request: Request, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    """DPDP Right to Erasure: permanently removes user records and private uploaded files."""
    uid = current_user["id"]
    stored_files: list[str] = []
    with get_db() as conn:
        rows = conn.execute("SELECT stored_filename FROM medical_documents WHERE user_id = ?", (uid,)).fetchall()
        stored_files = [r["stored_filename"] for r in rows]
        write_audit_log(
            conn,
            user_id=uid,
            actor_role=current_user["role"],
            action="account_deleted",
            resource_type="account",
            resource_id=uid,
            ip_address=get_client_ip(request),
        )
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))

    for fname in stored_files:
        fpath = config.STORAGE_DIR / fname
        if fpath.exists():
            fpath.unlink(missing_ok=True)

    revoke_token(current_user["jti"], current_user["exp"])
    return {"status": "deleted", "message": "Your account and all associated health records have been permanently deleted."}
