"""Platform Administration Router with strict RBAC and ZERO access to patient medical records."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import config
from ..database import get_db, utcnow_iso, write_audit_log
from ..security import get_client_ip, require_admin

router = APIRouter(prefix="/api/admin", tags=["Platform Administration"])


@router.get("/overview")
def admin_overview(
    request: Request,
    admin_user: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """System health, aggregate document processing status, AI usage, and audit monitoring.

    Strict Privacy Guardrail: Never returns patient medical documents, diagnoses,
    extracted lab values, prescriptions, or AI chat transcripts.
    """
    with get_db() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active_users = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0]
        total_docs = conn.execute("SELECT COUNT(*) FROM medical_documents").fetchone()[0]
        doc_statuses = {
            r["processing_status"]: r["cnt"]
            for r in conn.execute(
                "SELECT processing_status, COUNT(*) AS cnt FROM medical_documents GROUP BY processing_status"
            ).fetchall()
        }
        ai_queries = conn.execute("SELECT COUNT(*) FROM ai_messages WHERE role = 'assistant'").fetchone()[0]
        emergency_flags = conn.execute(
            "SELECT COUNT(*) FROM ai_messages WHERE emergency_flagged = 1"
        ).fetchone()[0]
        active_shares = conn.execute(
            "SELECT COUNT(*) FROM document_shares WHERE revoked = 0 AND expires_at > ?",
            (utcnow_iso(),),
        ).fetchone()[0]
        recent_errors = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, actor_role, action, resource_type, status, created_at
                FROM audit_logs WHERE status != 'success'
                ORDER BY created_at DESC LIMIT 20
                """
            ).fetchall()
        ]
        recent_activity = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, actor_role, action, resource_type, status, created_at
                FROM audit_logs ORDER BY created_at DESC LIMIT 25
                """
            ).fetchall()
        ]
        users_meta = [
            dict(r)
            for r in conn.execute(
                "SELECT id, email, role, email_verified, is_active, created_at FROM users ORDER BY created_at DESC LIMIT 50"
            ).fetchall()
        ]

        write_audit_log(
            conn,
            user_id=admin_user["id"],
            actor_role="admin",
            action="admin_overview_viewed",
            resource_type="platform_metrics",
            ip_address=get_client_ip(request),
        )

    return {
        "system_health": {
            "status": "healthy",
            "environment": config.APP_ENV,
            "ai_mode": "gemini_live" if config.GEMINI_API_KEY else "demo_offline",
            "storage_accessible": config.STORAGE_DIR.exists(),
            "timestamp": utcnow_iso(),
        },
        "metrics": {
            "total_users": total_users,
            "active_users": active_users,
            "total_documents_metadata_count": total_docs,
            "document_processing_status": doc_statuses,
            "total_ai_responses": ai_queries,
            "emergency_escalations_triggered": emergency_flags,
            "active_doctor_shares": active_shares,
        },
        "users": users_meta,
        "recent_errors": recent_errors,
        "recent_activity": recent_activity,
        "privacy_boundary_notice": (
            "Administrators have access only to operational telemetry and account metadata. "
            "Patient medical records, documents, and AI chat contents are strictly isolated and inaccessible."
        ),
    }


@router.patch("/users/{target_user_id}/status")
def toggle_user_active(
    target_user_id: str,
    is_active: bool,
    request: Request,
    admin_user: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    if target_user_id == admin_user["id"]:
        raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own account.")
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
            (int(is_active), utcnow_iso(), target_user_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="User not found.")
        write_audit_log(
            conn,
            user_id=admin_user["id"],
            actor_role="admin",
            action="admin_user_status_updated",
            resource_type="user",
            resource_id=target_user_id,
            ip_address=get_client_ip(request),
            metadata={"is_active": is_active},
        )
    return {"user_id": target_user_id, "is_active": is_active}
