"""Health Analytics & Secure Doctor Record Sharing Router."""
from __future__ import annotations

import json
import secrets
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse

from .. import config
from ..database import get_db, utcnow_iso, write_audit_log
from ..schemas import DocumentShareCreate, MeasurementCreate, ShareAccessVerifyRequest
from ..security import (
    create_signed_download_token,
    get_client_ip,
    get_current_user,
    hash_password,
    verify_password,
    verify_signed_download_token,
)

router = APIRouter(tags=["Health Analytics & Doctor Sharing"])


# ---------------------------------------------------------------------------
# Health Analytics (strictly user-entered or user-confirmed measurements)
# ---------------------------------------------------------------------------
@router.get("/api/analytics/measurements")
def get_measurements(
    measurement_type: str = Query("", max_length=60),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    uid = current_user["id"]
    with get_db() as conn:
        if measurement_type.strip():
            rows = conn.execute(
                """
                SELECT * FROM medical_measurements
                WHERE user_id = ? AND measurement_type = ?
                ORDER BY measured_at ASC
                """,
                (uid, measurement_type.strip().lower()),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM medical_measurements WHERE user_id = ? ORDER BY measured_at ASC",
                (uid,),
            ).fetchall()

    items = [dict(r) for r in rows]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        grouped[item["measurement_type"]].append(item)

    summaries: dict[str, dict[str, Any]] = {}
    for m_type, series in grouped.items():
        vals = [s["value_numeric"] for s in series]
        latest = series[-1]
        prev = series[-2] if len(series) >= 2 else None
        summaries[m_type] = {
            "count": len(series),
            "unit": latest["unit"],
            "latest_value": latest["value_numeric"],
            "latest_secondary": latest["secondary_value_numeric"],
            "latest_date": latest["measured_at"],
            "previous_value": prev["value_numeric"] if prev else None,
            "delta": round(latest["value_numeric"] - prev["value_numeric"], 2) if prev else None,
            "min_value": min(vals),
            "max_value": max(vals),
        }

    return {
        "measurements": items,
        "series": dict(grouped),
        "summaries": summaries,
        "non_diagnostic_notice": (
            "Charts display only measurements you entered or explicitly confirmed from reports. "
            "Visual trends are informational and do not constitute a medical diagnosis."
        ),
    }


@router.post("/api/analytics/measurements", status_code=status.HTTP_201_CREATED)
def add_measurement(
    payload: MeasurementCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    mid = str(uuid.uuid4())
    now = utcnow_iso()
    m_type = payload.measurement_type.strip().lower().replace(" ", "_")
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO medical_measurements (
                id, user_id, measurement_type, value_numeric, secondary_value_numeric,
                unit, measured_at, notes, source, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'manual', 0, ?)
            """,
            (
                mid, current_user["id"], m_type, payload.value_numeric,
                payload.secondary_value_numeric, payload.unit.strip(),
                payload.measured_at, payload.notes.strip(), now,
            ),
        )
    return {"id": mid, **payload.dict(), "measurement_type": m_type, "source": "manual", "created_at": now}


@router.delete("/api/analytics/measurements/{measurement_id}")
def delete_measurement(
    measurement_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM medical_measurements WHERE id = ? AND user_id = ?",
            (measurement_id, current_user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Measurement not found.")
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Doctor Record Sharing (Explicit selection, expiry, access code, revoke, audit)
# ---------------------------------------------------------------------------
@router.post("/api/shares", status_code=status.HTTP_201_CREATED)
def create_doctor_share(
    payload: DocumentShareCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    uid = current_user["id"]
    now = utcnow_iso()
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)).isoformat()

    with get_db() as conn:
        consent = conn.execute(
            "SELECT granted FROM user_consents WHERE user_id = ? AND consent_type = 'doctor_sharing'",
            (uid,),
        ).fetchone()
        if consent and not consent["granted"]:
            raise HTTPException(
                status_code=403,
                detail="Doctor record sharing consent is disabled. Enable it in Privacy & Consent settings.",
            )

        # Verify ALL selected documents belong strictly to current_user
        unique_ids = list(dict.fromkeys(payload.document_ids))
        placeholders = ",".join("?" for _ in unique_ids)
        owned_rows = conn.execute(
            f"SELECT id FROM medical_documents WHERE user_id = ? AND id IN ({placeholders})",
            [uid, *unique_ids],
        ).fetchall()
        owned_ids = {r["id"] for r in owned_rows}
        if len(owned_ids) != len(unique_ids):
            raise HTTPException(
                status_code=403,
                detail="One or more selected documents do not exist or do not belong to your account.",
            )

        share_id = str(uuid.uuid4())
        share_token = secrets.token_urlsafe(24)
        access_code = f"{secrets.randbelow(900000) + 100000}"

        conn.execute(
            """
            INSERT INTO document_shares (
                id, user_id, share_token, access_code_hash, recipient_label,
                document_ids_json, expires_at, revoked, access_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
            """,
            (
                share_id, uid, share_token, hash_password(access_code),
                payload.recipient_label.strip(), json.dumps(unique_ids), expires_at, now,
            ),
        )
        write_audit_log(
            conn,
            user_id=uid,
            actor_role=current_user["role"],
            action="doctor_share_created",
            resource_type="document_share",
            resource_id=share_id,
            ip_address=get_client_ip(request),
            metadata={"doc_count": len(unique_ids), "expires_at": expires_at},
        )

    return {
        "id": share_id,
        "share_token": share_token,
        "access_code": access_code,
        "share_url": f"/share/{share_token}",
        "recipient_label": payload.recipient_label.strip(),
        "document_ids": unique_ids,
        "expires_at": expires_at,
        "revoked": False,
        "created_at": now,
    }


@router.get("/api/shares")
def list_doctor_shares(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, share_token, recipient_label, document_ids_json, expires_at,
                   revoked, revoked_at, access_count, last_accessed_at, created_at
            FROM document_shares WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (current_user["id"],),
        ).fetchall()
    shares = []
    for r in rows:
        d = dict(r)
        d["document_ids"] = json.loads(d.pop("document_ids_json") or "[]")
        d["revoked"] = bool(d["revoked"])
        d["share_url"] = f"/share/{d['share_token']}"
        shares.append(d)
    return {"shares": shares}


@router.post("/api/shares/{share_id}/revoke")
def revoke_doctor_share(
    share_id: str,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    now = utcnow_iso()
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE document_shares SET revoked = 1, revoked_at = ? WHERE id = ? AND user_id = ?",
            (now, share_id, current_user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Share link not found.")
        write_audit_log(
            conn,
            user_id=current_user["id"],
            actor_role=current_user["role"],
            action="doctor_share_revoked",
            resource_type="document_share",
            resource_id=share_id,
            ip_address=get_client_ip(request),
        )
    return {"status": "revoked", "revoked_at": now}


@router.post("/api/shares/public/{share_token}/verify")
def verify_and_view_shared_records(
    share_token: str,
    payload: ShareAccessVerifyRequest,
    request: Request,
) -> dict[str, Any]:
    """Doctor portal endpoint: grants read-only access ONLY to explicitly shared documents."""
    now = utcnow_iso()
    with get_db() as conn:
        share = conn.execute(
            "SELECT * FROM document_shares WHERE share_token = ?", (share_token,)
        ).fetchone()
        if not share:
            raise HTTPException(status_code=404, detail="Share link not found.")
        if share["revoked"]:
            raise HTTPException(status_code=403, detail="This share link has been revoked by the patient.")
        if share["expires_at"] < now:
            raise HTTPException(status_code=403, detail="This share link has expired.")
        if not verify_password(payload.access_code.strip(), share["access_code_hash"]):
            write_audit_log(
                conn,
                user_id=share["user_id"],
                actor_role="doctor_guest",
                action="doctor_share_invalid_code",
                resource_type="document_share",
                resource_id=share["id"],
                status="failed",
                ip_address=get_client_ip(request),
            )
            raise HTTPException(status_code=403, detail="Invalid access code.")

        doc_ids = json.loads(share["document_ids_json"] or "[]")
        if not doc_ids:
            docs_out = []
        else:
            placeholders = ",".join("?" for _ in doc_ids)
            rows = conn.execute(
                f"""
                SELECT id, title, category, original_filename, mime_type, document_date,
                       hospital_or_doctor, notes, processing_status
                FROM medical_documents
                WHERE user_id = ? AND id IN ({placeholders})
                """,
                [share["user_id"], *doc_ids],
            ).fetchall()
            docs_out = []
            for r in rows:
                d = dict(r)
                sig, exp = create_signed_download_token(d["id"], f"share:{share_token}", ttl_seconds=600)
                d["signed_download_url"] = f"/api/shares/public/{share_token}/documents/{d['id']}/download?sig={sig}"
                d["signed_url_expires_at"] = exp
                # Attach confirmed extraction summary if available
                ext = conn.execute(
                    """
                    SELECT detected_document_type, extracted_measurements_json, ai_summary
                    FROM extracted_report_data
                    WHERE document_id = ? AND user_id = ? AND user_confirmed = 1
                    ORDER BY confirmed_at DESC LIMIT 1
                    """,
                    (d["id"], share["user_id"]),
                ).fetchone()
                if ext:
                    d["confirmed_extraction"] = {
                        "detected_document_type": ext["detected_document_type"],
                        "measurements": json.loads(ext["extracted_measurements_json"] or "[]"),
                        "ai_summary": ext["ai_summary"],
                    }
                docs_out.append(d)

        conn.execute(
            "UPDATE document_shares SET access_count = access_count + 1, last_accessed_at = ? WHERE id = ?",
            (now, share["id"]),
        )
        write_audit_log(
            conn,
            user_id=share["user_id"],
            actor_role="doctor_guest",
            action="doctor_share_accessed",
            resource_type="document_share",
            resource_id=share["id"],
            ip_address=get_client_ip(request),
            metadata={"doc_count": len(docs_out)},
        )

    return {
        "recipient_label": share["recipient_label"],
        "expires_at": share["expires_at"],
        "documents": docs_out,
    }


@router.get("/api/shares/public/{share_token}/documents/{doc_id}/download")
def download_shared_document(
    share_token: str,
    doc_id: str,
    sig: str = Query(...),
) -> FileResponse:
    """Download a single explicitly shared document using a share-scoped signed token."""
    if not verify_signed_download_token(doc_id, f"share:{share_token}", sig):
        raise HTTPException(status_code=403, detail="Invalid or expired share download link.")

    now = utcnow_iso()
    with get_db() as conn:
        share = conn.execute(
            "SELECT user_id, document_ids_json, expires_at, revoked FROM document_shares WHERE share_token = ?",
            (share_token,),
        ).fetchone()
        if not share or share["revoked"] or share["expires_at"] < now:
            raise HTTPException(status_code=403, detail="Share link is no longer active.")
        allowed_ids = set(json.loads(share["document_ids_json"] or "[]"))
        if doc_id not in allowed_ids:
            raise HTTPException(status_code=403, detail="This document is not included in this share.")

        doc = conn.execute(
            "SELECT stored_filename, original_filename, mime_type FROM medical_documents WHERE id = ? AND user_id = ?",
            (doc_id, share["user_id"]),
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Shared document not found.")

    fpath = config.STORAGE_DIR / doc["stored_filename"]
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(path=str(fpath), media_type=doc["mime_type"], filename=doc["original_filename"])
