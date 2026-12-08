"""Personal Medical Vault & AI Medical Document Analyzer Router."""
from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse

from .. import config
from ..ai_service import analyze_medical_document_with_ai
from ..database import get_db, row_to_dict, utcnow_iso, write_audit_log
from ..ocr_service import (
    detect_document_type,
    extract_measurements_from_text,
    extract_text_from_document,
    validate_file_magic,
)
from ..schemas import ConfirmExtractionRequest
from ..security import (
    create_signed_download_token,
    get_client_ip,
    get_current_user,
    verify_signed_download_token,
)

router = APIRouter(prefix="/api/vault", tags=["Medical Vault & Document Analyzer"])

ALLOWED_CATEGORIES = {
    "prescription", "blood_report", "urine_report", "xray", "mri",
    "ct_scan", "medical_certificate", "discharge_summary", "vaccination", "other",
}


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(...),
    category: str = Form("other"),
    document_date: str = Form(""),
    hospital_or_doctor: str = Form(""),
    notes: str = Form(""),
    tags: str = Form(""),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid document category.")

    data = await file.read()
    try:
        ext, canonical_mime = validate_file_magic(
            file.filename or "upload.bin",
            file.content_type or "",
            data,
            config.MAX_UPLOAD_SIZE_BYTES,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    doc_id = str(uuid.uuid4())
    stored_filename = f"{current_user['id']}_{doc_id}{ext}"
    dest_path = config.STORAGE_DIR / stored_filename
    dest_path.write_bytes(data)

    sha256_digest = hashlib.sha256(data).hexdigest()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()][:15]
    now = utcnow_iso()

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO medical_documents (
                id, user_id, title, category, original_filename, stored_filename,
                mime_type, file_size_bytes, sha256_hash, document_date,
                hospital_or_doctor, notes, tags_json, processing_status, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'uploaded', 0, ?)
            """,
            (
                doc_id,
                current_user["id"],
                title.strip()[:180],
                category,
                Path(file.filename or f"document{ext}").name[:180],
                stored_filename,
                canonical_mime,
                len(data),
                sha256_digest,
                document_date.strip(),
                hospital_or_doctor.strip()[:160],
                notes.strip()[:2000],
                json.dumps(tag_list),
                now,
            ),
        )
        write_audit_log(
            conn,
            user_id=current_user["id"],
            actor_role=current_user["role"],
            action="document_uploaded",
            resource_type="medical_document",
            resource_id=doc_id,
            ip_address=get_client_ip(request),
            metadata={"category": category, "mime_type": canonical_mime, "size_bytes": len(data)},
        )

    return {
        "id": doc_id,
        "title": title.strip()[:180],
        "category": category,
        "original_filename": Path(file.filename or f"document{ext}").name[:180],
        "mime_type": canonical_mime,
        "file_size_bytes": len(data),
        "document_date": document_date.strip(),
        "hospital_or_doctor": hospital_or_doctor.strip()[:160],
        "notes": notes.strip()[:2000],
        "tags": tag_list,
        "processing_status": "uploaded",
        "created_at": now,
    }


@router.get("/documents")
def list_documents(
    q: str = Query("", max_length=120),
    category: str = Query("", max_length=40),
    sort: str = Query("newest", regex="^(newest|oldest|title)$"),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    uid = current_user["id"]
    clauses = ["user_id = ?"]
    params: list[Any] = [uid]

    if category and category in ALLOWED_CATEGORIES:
        clauses.append("category = ?")
        params.append(category)

    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR hospital_or_doctor LIKE ? OR notes LIKE ? OR tags_json LIKE ?)")
        params.extend([like, like, like, like])

    order_sql = {
        "newest": "COALESCE(NULLIF(document_date, ''), created_at) DESC",
        "oldest": "COALESCE(NULLIF(document_date, ''), created_at) ASC",
        "title": "title ASC",
    }[sort]

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT id, title, category, original_filename, mime_type, file_size_bytes,
                   document_date, hospital_or_doctor, notes, tags_json, processing_status,
                   is_demo, created_at
            FROM medical_documents
            WHERE {' AND '.join(clauses)}
            ORDER BY {order_sql}
            """,
            params,
        ).fetchall()

    docs = []
    for r in rows:
        item = dict(r)
        item["tags"] = json.loads(item.pop("tags_json", "[]") or "[]")
        sig, exp = create_signed_download_token(item["id"], uid)
        item["signed_download_url"] = f"/api/vault/documents/{item['id']}/download?sig={sig}&uid={uid}"
        item["signed_url_expires_at"] = exp
        docs.append(item)
    return {"documents": docs}


@router.get("/documents/{doc_id}")
def get_document_detail(doc_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    uid = current_user["id"]
    with get_db() as conn:
        doc = row_to_dict(
            conn.execute(
                "SELECT * FROM medical_documents WHERE id = ? AND user_id = ?", (doc_id, uid)
            ).fetchone()
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Medical document not found.")
        extraction = row_to_dict(
            conn.execute(
                "SELECT * FROM extracted_report_data WHERE document_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 1",
                (doc_id, uid),
            ).fetchone()
        )

    doc["tags"] = json.loads(doc.pop("tags_json", "[]") or "[]")
    doc.pop("stored_filename", None)  # Never expose internal storage paths
    sig, exp = create_signed_download_token(doc_id, uid)
    doc["signed_download_url"] = f"/api/vault/documents/{doc_id}/download?sig={sig}&uid={uid}"
    doc["signed_url_expires_at"] = exp

    if extraction:
        extraction["extracted_measurements"] = json.loads(extraction.pop("extracted_measurements_json", "[]") or "[]")
        extraction["flagged_values"] = json.loads(extraction.pop("flagged_values_json", "[]") or "[]")
        extraction["user_confirmed"] = bool(extraction["user_confirmed"])

    return {"document": doc, "extraction": extraction}


@router.get("/documents/{doc_id}/download")
def download_document(
    doc_id: str,
    sig: str = Query(...),
    uid: str = Query(...),
    inline: bool = Query(False),
) -> FileResponse:
    """Controlled private file access verified via HMAC time-limited signed token."""
    if not verify_signed_download_token(doc_id, uid, sig):
        raise HTTPException(status_code=403, detail="Signed download link is invalid or expired.")

    with get_db() as conn:
        doc = conn.execute(
            "SELECT stored_filename, original_filename, mime_type FROM medical_documents WHERE id = ? AND user_id = ?",
            (doc_id, uid),
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

    fpath = config.STORAGE_DIR / doc["stored_filename"]
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Stored file not found.")

    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=str(fpath),
        media_type=doc["mime_type"],
        filename=doc["original_filename"],
        headers={"Content-Disposition": f'{disposition}; filename="{doc["original_filename"]}"'},
    )


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: str,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    uid = current_user["id"]
    with get_db() as conn:
        doc = conn.execute(
            "SELECT stored_filename FROM medical_documents WHERE id = ? AND user_id = ?", (doc_id, uid)
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        conn.execute("DELETE FROM medical_documents WHERE id = ? AND user_id = ?", (doc_id, uid))
        write_audit_log(
            conn,
            user_id=uid,
            actor_role=current_user["role"],
            action="document_deleted",
            resource_type="medical_document",
            resource_id=doc_id,
            ip_address=get_client_ip(request),
        )

    fpath = config.STORAGE_DIR / doc["stored_filename"]
    if fpath.exists():
        fpath.unlink(missing_ok=True)
    return {"status": "deleted"}


@router.post("/documents/{doc_id}/analyze")
def analyze_document(
    doc_id: str,
    request: Request,
    explain_simple: bool = Query(True),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Run real OCR + AI Medical Document Analyzer while preserving the original file untouched."""
    uid = current_user["id"]
    with get_db() as conn:
        consent = conn.execute(
            "SELECT granted FROM user_consents WHERE user_id = ? AND consent_type = 'ocr_processing'",
            (uid,),
        ).fetchone()
        if consent and not consent["granted"]:
            raise HTTPException(
                status_code=403,
                detail="OCR & document processing consent is disabled. Enable it in Privacy & Consent settings.",
            )

        doc = conn.execute(
            "SELECT * FROM medical_documents WHERE id = ? AND user_id = ?", (doc_id, uid)
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Medical document not found.")

    fpath = config.STORAGE_DIR / doc["stored_filename"]
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Original uploaded file missing from private vault.")

    ocr = extract_text_from_document(fpath, doc["mime_type"])
    detected_type = detect_document_type(ocr["raw_text"], fallback_category=doc["category"])
    measurements, flagged = extract_measurements_from_text(ocr["raw_text"])

    ai_out = analyze_medical_document_with_ai(
        raw_ocr_text=ocr["raw_text"],
        detected_type=detected_type,
        measurements=measurements,
        flagged=flagged,
        ocr_quality=ocr["ocr_quality"],
        explain_simple=explain_simple,
    )

    ext_id = str(uuid.uuid4())
    now = utcnow_iso()
    proc_status = "needs_review" if ocr["ocr_quality"] == "manual_review_required" else "extracted"

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO extracted_report_data (
                id, document_id, user_id, raw_ocr_text, detected_document_type, ocr_quality,
                extracted_measurements_json, ai_summary, simple_explanation, flagged_values_json,
                analysis_mode, user_confirmed, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                ext_id,
                doc_id,
                uid,
                ocr["raw_text"],
                detected_type,
                ocr["ocr_quality"],
                json.dumps(measurements),
                ai_out["ai_summary"],
                ai_out["simple_explanation"],
                json.dumps(flagged),
                ai_out["analysis_mode"],
                now,
                now,
            ),
        )
        conn.execute(
            "UPDATE medical_documents SET processing_status = ? WHERE id = ? AND user_id = ?",
            (proc_status, doc_id, uid),
        )
        write_audit_log(
            conn,
            user_id=uid,
            actor_role=current_user["role"],
            action="document_analyzed",
            resource_type="extracted_report_data",
            resource_id=ext_id,
            ip_address=get_client_ip(request),
            metadata={
                "ocr_quality": ocr["ocr_quality"],
                "analysis_mode": ai_out["analysis_mode"],
                "injection_detected": ocr["injection_detected"],
            },
        )

    return {
        "extraction_id": ext_id,
        "document_id": doc_id,
        "processing_status": proc_status,
        "detected_document_type": detected_type,
        "ocr_quality": ocr["ocr_quality"],
        "ocr_warning": ocr["warning"],
        "injection_sanitized": ocr["injection_detected"],
        "factual_extracted_data": {
            "raw_ocr_text": ocr["raw_text"],
            "measurements": measurements,
            "flagged_outside_report_range": flagged,
        },
        "ai_generated_explanation": {
            "analysis_mode": ai_out["analysis_mode"],
            "summary": ai_out["ai_summary"],
            "simple_explanation": ai_out["simple_explanation"],
            "medical_terms_explained": ai_out["medical_terms_explained"],
            "disclaimer": ai_out["disclaimer"],
        },
        "user_confirmed": False,
    }


@router.post("/documents/{doc_id}/confirm-extraction")
def confirm_extraction(
    doc_id: str,
    payload: ConfirmExtractionRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Allow the user to review, correct, and confirm extracted report facts before saving."""
    uid = current_user["id"]
    now = utcnow_iso()
    with get_db() as conn:
        ext = conn.execute(
            "SELECT * FROM extracted_report_data WHERE document_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 1",
            (doc_id, uid),
        ).fetchone()
        if not ext:
            raise HTTPException(status_code=404, detail="No extraction found for this document. Run Analyze first.")

        doc = conn.execute(
            "SELECT document_date, title FROM medical_documents WHERE id = ? AND user_id = ?", (doc_id, uid)
        ).fetchone()

        detected = payload.detected_document_type or ext["detected_document_type"]
        measurements = payload.extracted_measurements
        flagged = [m for m in measurements if m.get("status") in {"below_reference", "above_reference"}]

        conn.execute(
            """
            UPDATE extracted_report_data
            SET detected_document_type = ?, extracted_measurements_json = ?, flagged_values_json = ?,
                user_confirmed = 1, confirmed_at = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (detected, json.dumps(measurements), json.dumps(flagged), now, now, ext["id"], uid),
        )
        conn.execute(
            "UPDATE medical_documents SET processing_status = 'confirmed' WHERE id = ? AND user_id = ?",
            (doc_id, uid),
        )

        saved_to_analytics = 0
        if payload.save_measurements_to_analytics:
            measured_at = (doc["document_date"] if doc and doc["document_date"] else now[:10]) + "T09:00:00Z"
            for m in measurements:
                if isinstance(m.get("value"), (int, float)) and m.get("name") and m.get("unit"):
                    conn.execute(
                        """
                        INSERT INTO medical_measurements (
                            id, user_id, measurement_type, value_numeric, secondary_value_numeric,
                            unit, measured_at, notes, source, is_demo, created_at
                        ) VALUES (?, ?, ?, ?, NULL, ?, ?, ?, 'confirmed_extraction', 0, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            uid,
                            str(m["name"]).strip().lower().replace(" ", "_")[:60],
                            float(m["value"]),
                            str(m["unit"])[:30],
                            measured_at,
                            f"Confirmed from report: {doc['title'] if doc else doc_id}",
                            now,
                        ),
                    )
                    saved_to_analytics += 1

    return {
        "status": "confirmed",
        "extraction_id": ext["id"],
        "confirmed_at": now,
        "saved_measurements_to_analytics": saved_to_analytics,
    }
