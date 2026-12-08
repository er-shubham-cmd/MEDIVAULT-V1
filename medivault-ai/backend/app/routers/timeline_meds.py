"""Personal Medical History Timeline & Medicine Management Router."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ..database import get_db, utcnow_iso
from ..schemas import (
    MedicationCreate,
    MedicationStatusUpdate,
    ReminderStatusUpdate,
    TimelineCreate,
    TimelineUpdate,
)
from ..security import get_current_user

router = APIRouter(tags=["Timeline & Medicine Management"])


# ---------------------------------------------------------------------------
# Chronological Medical History Timeline
# ---------------------------------------------------------------------------
@router.get("/api/timeline")
def list_timeline(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM medical_timeline WHERE user_id = ? ORDER BY event_date DESC, created_at DESC",
            (current_user["id"],),
        ).fetchall()
    return {"events": [dict(r) for r in rows]}


@router.post("/api/timeline", status_code=status.HTTP_201_CREATED)
def create_timeline_event(
    payload: TimelineCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    uid = current_user["id"]
    eid = str(uuid.uuid4())
    now = utcnow_iso()
    with get_db() as conn:
        if payload.linked_document_id:
            doc = conn.execute(
                "SELECT id FROM medical_documents WHERE id = ? AND user_id = ?",
                (payload.linked_document_id, uid),
            ).fetchone()
            if not doc:
                raise HTTPException(status_code=404, detail="Linked document not found.")
        conn.execute(
            """
            INSERT INTO medical_timeline (
                id, user_id, event_date, event_type, title, description,
                doctor_or_facility, recovery_notes, linked_document_id, is_demo, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                eid, uid, payload.event_date, payload.event_type, payload.title.strip(),
                payload.description.strip(), payload.doctor_or_facility.strip(),
                payload.recovery_notes.strip(), payload.linked_document_id, now, now,
            ),
        )
    return {"id": eid, **payload.dict(), "created_at": now}


@router.put("/api/timeline/{event_id}")
def update_timeline_event(
    event_id: str,
    payload: TimelineUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    updates = {k: v for k, v in payload.dict(exclude_none=True).items()}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update.")
    updates["updated_at"] = utcnow_iso()
    cols = ", ".join(f"{k} = ?" for k in updates.keys())
    vals = list(updates.values()) + [event_id, current_user["id"]]

    with get_db() as conn:
        cur = conn.execute(f"UPDATE medical_timeline SET {cols} WHERE id = ? AND user_id = ?", vals)
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Timeline event not found.")
        row = conn.execute("SELECT * FROM medical_timeline WHERE id = ?", (event_id,)).fetchone()
    return {"event": dict(row)}


@router.delete("/api/timeline/{event_id}")
def delete_timeline_event(event_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM medical_timeline WHERE id = ? AND user_id = ?", (event_id, current_user["id"])
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Timeline event not found.")
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Medicine Management & Reminders (strictly user-recorded prescriptions)
# ---------------------------------------------------------------------------
@router.get("/api/medications")
def list_medications(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    uid = current_user["id"]
    with get_db() as conn:
        meds = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM medication_records WHERE user_id = ? ORDER BY status ASC, start_date DESC",
                (uid,),
            ).fetchall()
        ]
        reminders = [
            dict(r)
            for r in conn.execute(
                """
                SELECT r.*, m.medicine_name, m.dosage, m.frequency
                FROM medication_reminders r
                JOIN medication_records m ON m.id = r.medication_id
                WHERE r.user_id = ?
                ORDER BY r.scheduled_for DESC LIMIT 50
                """,
                (uid,),
            ).fetchall()
        ]
    for m in meds:
        m["schedule_times"] = json.loads(m.pop("schedule_times_json", '["08:00"]') or '["08:00"]')
    missed_count = sum(1 for r in reminders if r["status"] == "missed")
    return {
        "medications": meds,
        "reminders": reminders,
        "missed_reminders_count": missed_count,
        "safety_notice": "Reminders reflect your own recorded prescription details. MediVault AI never generates or alters medication dosages.",
    }


@router.post("/api/medications", status_code=status.HTTP_201_CREATED)
def create_medication(
    payload: MedicationCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    uid = current_user["id"]
    mid = str(uuid.uuid4())
    now = utcnow_iso()
    today = datetime.now(timezone.utc)

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO medication_records (
                id, user_id, medicine_name, dosage, frequency, schedule_times_json,
                start_date, end_date, prescribing_doctor, instructions, status, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 0, ?)
            """,
            (
                mid, uid, payload.medicine_name.strip(), payload.dosage.strip(),
                payload.frequency.strip(), json.dumps(payload.schedule_times),
                payload.start_date, payload.end_date, payload.prescribing_doctor.strip(),
                payload.instructions.strip(), now,
            ),
        )
        # Generate upcoming reminders based on user's recorded schedule times
        created_reminders = []
        for idx, t_str in enumerate(payload.schedule_times[:4]):
            rem_id = str(uuid.uuid4())
            sched_dt = (today + timedelta(hours=idx + 1)).isoformat()
            if ":" in t_str:
                try:
                    hh, mm = [int(x) for x in t_str.split(":")[:2]]
                    candidate = today.replace(hour=max(0, min(23, hh)), minute=max(0, min(59, mm)), second=0, microsecond=0)
                    if candidate < today:
                        candidate += timedelta(days=1)
                    sched_dt = candidate.isoformat()
                except ValueError:
                    pass
            conn.execute(
                "INSERT INTO medication_reminders (id, medication_id, user_id, scheduled_for, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)",
                (rem_id, mid, uid, sched_dt, now),
            )
            created_reminders.append({"id": rem_id, "scheduled_for": sched_dt, "status": "pending"})

    return {"id": mid, **payload.dict(), "status": "active", "reminders": created_reminders, "created_at": now}


@router.patch("/api/medications/{med_id}/status")
def update_medication_status(
    med_id: str,
    payload: MedicationStatusUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE medication_records SET status = ? WHERE id = ? AND user_id = ?",
            (payload.status, med_id, current_user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Medication record not found.")
    return {"status": payload.status}


@router.delete("/api/medications/{med_id}")
def delete_medication(med_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM medication_records WHERE id = ? AND user_id = ?", (med_id, current_user["id"])
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Medication record not found.")
    return {"status": "deleted"}


@router.patch("/api/reminders/{reminder_id}")
def update_reminder_status(
    reminder_id: str,
    payload: ReminderStatusUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    now = utcnow_iso()
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE medication_reminders SET status = ?, acted_at = ? WHERE id = ? AND user_id = ?",
            (payload.status, now, reminder_id, current_user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"id": reminder_id, "status": payload.status, "acted_at": now}
