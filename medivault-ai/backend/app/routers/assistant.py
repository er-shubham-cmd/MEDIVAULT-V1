"""MediVault AI Health Assistant & Consent-Gated RAG Router."""
from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..ai_service import generate_health_assistant_reply, retrieve_relevant_records
from ..database import get_db, utcnow_iso, write_audit_log
from ..schemas import AssistantMessageRequest
from ..security import get_client_ip, get_current_user

router = APIRouter(prefix="/api/assistant", tags=["MediVault AI Health Assistant"])


@router.get("/conversations")
def list_conversations(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM ai_conversations WHERE user_id = ? ORDER BY updated_at DESC LIMIT 30",
            (current_user["id"],),
        ).fetchall()
    return {"conversations": [dict(r) for r in rows]}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    uid = current_user["id"]
    with get_db() as conn:
        conv = conn.execute(
            "SELECT * FROM ai_conversations WHERE id = ? AND user_id = ?", (conversation_id, uid)
        ).fetchone()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        msgs = conn.execute(
            "SELECT * FROM ai_messages WHERE conversation_id = ? AND user_id = ? ORDER BY created_at ASC",
            (conversation_id, uid),
        ).fetchall()

    parsed_msgs = []
    for m in msgs:
        d = dict(m)
        d["structured_response"] = json.loads(d.pop("structured_response_json") or "null")
        d["retrieved_records"] = json.loads(d.pop("retrieved_records_json") or "[]")
        d["emergency_flagged"] = bool(d["emergency_flagged"])
        parsed_msgs.append(d)

    return {"conversation": dict(conv), "messages": parsed_msgs}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM ai_conversations WHERE id = ? AND user_id = ?", (conversation_id, current_user["id"])
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"status": "deleted"}


@router.post("/chat")
def chat_with_assistant(
    payload: AssistantMessageRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    uid = current_user["id"]
    now = utcnow_iso()

    with get_db() as conn:
        # Check persistent DPDP consent for AI medical history access
        consent_row = conn.execute(
            "SELECT granted FROM user_consents WHERE user_id = ? AND consent_type = 'ai_history_access'",
            (uid,),
        ).fetchone()
        consent_granted = bool(consent_row["granted"]) if consent_row else False
        history_authorized = bool(consent_granted and payload.authorize_history_access)

        # Ensure conversation belongs to this user or create a new one
        conv_id = payload.conversation_id
        if conv_id:
            conv = conn.execute(
                "SELECT id FROM ai_conversations WHERE id = ? AND user_id = ?", (conv_id, uid)
            ).fetchone()
            if not conv:
                raise HTTPException(status_code=404, detail="Conversation not found.")
        else:
            conv_id = str(uuid.uuid4())
            title = payload.message.strip()[:70] or "Health Consultation"
            conn.execute(
                "INSERT INTO ai_conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (conv_id, uid, title, now, now),
            )

        # Retrieve recent conversation turns for continuity
        recent_rows = conn.execute(
            "SELECT role, content FROM ai_messages WHERE conversation_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 6",
            (conv_id, uid),
        ).fetchall()
        recent_turns = [{"role": r["role"], "content": r["content"]} for r in reversed(recent_rows)]

        # RAG retrieval strictly scoped to this user & consent
        retrieved_records = (
            retrieve_relevant_records(conn, user_id=uid, query=payload.message, max_records=6)
            if history_authorized
            else []
        )

        # Save user message
        user_msg_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO ai_messages (id, conversation_id, user_id, role, content, retrieved_records_json, emergency_flagged, created_at)
            VALUES (?, ?, ?, 'user', ?, '[]', 0, ?)
            """,
            (user_msg_id, conv_id, uid, payload.message.strip(), now),
        )

        # Generate structured safety-first reply
        ai_res = generate_health_assistant_reply(
            user_message=payload.message.strip(),
            retrieved_records=retrieved_records,
            history_authorized=history_authorized,
            recent_turns=recent_turns,
        )

        asst_msg_id = str(uuid.uuid4())
        asst_now = utcnow_iso()
        conn.execute(
            """
            INSERT INTO ai_messages (
                id, conversation_id, user_id, role, content,
                structured_response_json, retrieved_records_json, emergency_flagged, analysis_mode, created_at
            ) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, ?, ?)
            """,
            (
                asst_msg_id,
                conv_id,
                uid,
                ai_res["reply"],
                json.dumps(ai_res["structured"]),
                json.dumps(retrieved_records),
                int(ai_res["emergency_flagged"]),
                ai_res["analysis_mode"],
                asst_now,
            ),
        )
        conn.execute("UPDATE ai_conversations SET updated_at = ? WHERE id = ?", (asst_now, conv_id))
        write_audit_log(
            conn,
            user_id=uid,
            actor_role=current_user["role"],
            action="ai_assistant_query",
            resource_type="ai_conversation",
            resource_id=conv_id,
            ip_address=get_client_ip(request),
            metadata={
                "history_authorized": history_authorized,
                "records_retrieved": len(retrieved_records),
                "emergency_flagged": ai_res["emergency_flagged"],
                "analysis_mode": ai_res["analysis_mode"],
            },
        )

    return {
        "conversation_id": conv_id,
        "message_id": asst_msg_id,
        "reply": ai_res["reply"],
        "emergency_flagged": ai_res["emergency_flagged"],
        "analysis_mode": ai_res["analysis_mode"],
        "history_authorized": history_authorized,
        "retrieved_records": retrieved_records,
        "structured_response": ai_res["structured"],
    }
