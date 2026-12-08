"""Personal Health Dashboard, Conditions, Allergies, Vaccinations, Consultations, and Demo Mode."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ..database import get_db, row_to_dict, utcnow_iso
from ..schemas import AllergyCreate, ConditionCreate, ConsultationCreate, VaccinationCreate
from ..security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Personal Health Dashboard"])


@router.get("/summary")
def get_dashboard_summary(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    uid = current_user["id"]
    with get_db() as conn:
        profile = row_to_dict(conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (uid,)).fetchone()) or {}
        doc_count = conn.execute("SELECT COUNT(*) FROM medical_documents WHERE user_id = ?", (uid,)).fetchone()[0]
        active_meds = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM medication_records WHERE user_id = ? AND status = 'active' ORDER BY created_at DESC",
                (uid,),
            ).fetchall()
        ]
        allergies = [
            dict(r)
            for r in conn.execute("SELECT * FROM allergies WHERE user_id = ? ORDER BY created_at DESC", (uid,)).fetchall()
        ]
        conditions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM medical_conditions WHERE user_id = ? ORDER BY created_at DESC", (uid,)
            ).fetchall()
        ]
        vaccinations = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM vaccinations WHERE user_id = ? ORDER BY date_administered DESC", (uid,)
            ).fetchall()
        ]
        consultations = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM doctor_consultations WHERE user_id = ? ORDER BY consultation_date DESC LIMIT 10", (uid,)
            ).fetchall()
        ]
        upcoming_reminders = [
            dict(r)
            for r in conn.execute(
                """
                SELECT r.*, m.medicine_name, m.dosage
                FROM medication_reminders r
                JOIN medication_records m ON m.id = r.medication_id
                WHERE r.user_id = ? AND r.status = 'pending'
                ORDER BY r.scheduled_for ASC LIMIT 8
                """,
                (uid,),
            ).fetchall()
        ]
        recent_timeline = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM medical_timeline WHERE user_id = ? ORDER BY event_date DESC LIMIT 8", (uid,)
            ).fetchall()
        ]
        recent_measurements = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM medical_measurements WHERE user_id = ? ORDER BY measured_at DESC LIMIT 12", (uid,)
            ).fetchall()
        ]
        recent_activity = [
            dict(r)
            for r in conn.execute(
                """
                SELECT action, resource_type, status, created_at
                FROM audit_logs WHERE user_id = ?
                ORDER BY created_at DESC LIMIT 10
                """,
                (uid,),
            ).fetchall()
        ]
        demo_count = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM medical_conditions WHERE user_id = ? AND is_demo = 1) +
                (SELECT COUNT(*) FROM allergies WHERE user_id = ? AND is_demo = 1) +
                (SELECT COUNT(*) FROM medication_records WHERE user_id = ? AND is_demo = 1)
            """,
            (uid, uid, uid),
        ).fetchone()[0]

    return {
        "profile": profile,
        "counts": {
            "total_documents": doc_count,
            "active_medications": len(active_meds),
            "known_allergies": len(allergies),
            "medical_conditions": len(conditions),
            "vaccinations": len(vaccinations),
            "upcoming_reminders": len(upcoming_reminders),
        },
        "active_medications": active_meds,
        "allergies": allergies,
        "conditions": conditions,
        "vaccinations": vaccinations,
        "consultations": consultations,
        "upcoming_reminders": upcoming_reminders,
        "recent_timeline": recent_timeline,
        "recent_measurements": recent_measurements,
        "recent_activity": recent_activity,
        "has_demo_data": demo_count > 0,
    }


@router.post("/conditions", status_code=status.HTTP_201_CREATED)
def add_condition(payload: ConditionCreate, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    cid = str(uuid.uuid4())
    now = utcnow_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO medical_conditions (id, user_id, condition_name, status, diagnosed_date, diagnosing_doctor, notes, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (cid, current_user["id"], payload.condition_name, payload.status, payload.diagnosed_date, payload.diagnosing_doctor, payload.notes, now),
        )
    return {"id": cid, **payload.dict(), "created_at": now}


@router.delete("/conditions/{condition_id}")
def delete_condition(condition_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM medical_conditions WHERE id = ? AND user_id = ?", (condition_id, current_user["id"])
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Condition not found.")
    return {"status": "deleted"}


@router.post("/allergies", status_code=status.HTTP_201_CREATED)
def add_allergy(payload: AllergyCreate, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    aid = str(uuid.uuid4())
    now = utcnow_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO allergies (id, user_id, allergen, reaction, severity, notes, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (aid, current_user["id"], payload.allergen, payload.reaction, payload.severity, payload.notes, now),
        )
    return {"id": aid, **payload.dict(), "created_at": now}


@router.delete("/allergies/{allergy_id}")
def delete_allergy(allergy_id: str, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM allergies WHERE id = ? AND user_id = ?", (allergy_id, current_user["id"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Allergy record not found.")
    return {"status": "deleted"}


@router.post("/vaccinations", status_code=status.HTTP_201_CREATED)
def add_vaccination(payload: VaccinationCreate, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    vid = str(uuid.uuid4())
    now = utcnow_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO vaccinations (id, user_id, vaccine_name, dose_number, date_administered, provider, notes, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (vid, current_user["id"], payload.vaccine_name, payload.dose_number, payload.date_administered, payload.provider, payload.notes, now),
        )
    return {"id": vid, **payload.dict(), "created_at": now}


@router.post("/consultations", status_code=status.HTTP_201_CREATED)
def add_consultation(payload: ConsultationCreate, current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    cid = str(uuid.uuid4())
    now = utcnow_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO doctor_consultations (id, user_id, doctor_name, specialty, hospital_or_clinic, consultation_date, reason, summary, follow_up_date, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (cid, current_user["id"], payload.doctor_name, payload.specialty, payload.hospital_or_clinic, payload.consultation_date, payload.reason, payload.summary, payload.follow_up_date, now),
        )
    return {"id": cid, **payload.dict(), "created_at": now}


@router.post("/demo-seed")
def seed_clearly_marked_demo_data(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    """Opt-in clearly marked synthetic demo dataset (never presented as real patient records)."""
    uid = current_user["id"]
    now = utcnow_iso()
    today = datetime.now(timezone.utc)
    with get_db() as conn:
        # Avoid duplicate demo seeds
        existing = conn.execute("SELECT COUNT(*) FROM medical_conditions WHERE user_id = ? AND is_demo = 1", (uid,)).fetchone()[0]
        if existing > 0:
            return {"status": "already_seeded", "message": "Clearly marked sample demo data is already active."}

        conn.execute(
            "INSERT INTO medical_conditions VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (str(uuid.uuid4()), uid, "[DEMO] Mild Iron-Deficiency Anemia", "monitoring", "2026-08-14", "Dr. A. Sen", "Synthetic demo sample record.", now),
        )
        conn.execute(
            "INSERT INTO allergies VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (str(uuid.uuid4()), uid, "[DEMO] Penicillin", "Skin rash", "moderate", "Synthetic demo sample allergy.", now),
        )
        conn.execute(
            "INSERT INTO vaccinations VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (str(uuid.uuid4()), uid, "[DEMO] Annual Influenza Vaccine", "Dose 1", "2026-10-05", "City Health Clinic", "Synthetic demo record.", now),
        )
        med_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO medication_records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 1, ?)",
            (med_id, uid, "[DEMO] Ferrous Ascorbate", "100 mg", "Once daily after lunch", json.dumps(["13:30"]), "2026-11-01", "2027-01-31", "Dr. A. Sen", "Synthetic demo prescription.", now),
        )
        conn.execute(
            "INSERT INTO medication_reminders VALUES (?, ?, ?, ?, 'pending', NULL, ?)",
            (str(uuid.uuid4()), med_id, uid, (today + timedelta(hours=3)).isoformat(), now),
        )
        conn.execute(
            "INSERT INTO medical_timeline VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 1, ?, ?)",
            (str(uuid.uuid4()), uid, "2026-11-12", "test", "[DEMO] Routine Blood Panel", "Synthetic sample CBC & fasting glucose check.", "Metro Diagnostics", "Follow-up scheduled.", now, now),
        )
        for idx, (bp_sys, bp_dia, glu, wt) in enumerate([(124, 80, 96, 68.5), (121, 78, 94, 68.2), (118, 76, 92, 67.9)]):
            dt = (today - timedelta(days=(2 - idx) * 14)).isoformat()
            conn.execute(
                "INSERT INTO medical_measurements VALUES (?, ?, 'blood_pressure', ?, ?, 'mmHg', ?, '[DEMO] Home cuff reading', 'manual', 1, ?)",
                (str(uuid.uuid4()), uid, bp_sys, bp_dia, dt, now),
            )
            conn.execute(
                "INSERT INTO medical_measurements VALUES (?, ?, 'blood_glucose', ?, NULL, 'mg/dL', ?, '[DEMO] Fasting reading', 'manual', 1, ?)",
                (str(uuid.uuid4()), uid, glu, dt, now),
            )
            conn.execute(
                "INSERT INTO medical_measurements VALUES (?, ?, 'weight', ?, NULL, 'kg', ?, '[DEMO] Morning weight', 'manual', 1, ?)",
                (str(uuid.uuid4()), uid, wt, dt, now),
            )
    return {"status": "seeded", "message": "Clearly marked sample demo records added."}


@router.delete("/demo-seed")
def clear_demo_data(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    uid = current_user["id"]
    with get_db() as conn:
        for table in [
            "medical_conditions",
            "allergies",
            "vaccinations",
            "doctor_consultations",
            "medical_timeline",
            "medication_records",
            "medical_measurements",
            "medical_documents",
        ]:
            conn.execute(f"DELETE FROM {table} WHERE user_id = ? AND is_demo = 1", (uid,))
    return {"status": "cleared", "message": "All sample demo records removed."}
