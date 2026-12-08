"""Authenticated College Reception Desk endpoints: PIN auth, private images, custody, handover, dispute."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from app.config import PRIVATE_ORIGINALS_DIR
from app.db import db_session, expire_stale_claims, record_audit_log
from app.models import (
    ReceptionAuthRequest,
    ReceptionAuthResponse,
    ReceptionDepositRequest,
    ReceptionDisputeRequest,
    ReceptionLookupResponse,
    ReceptionRedeemRequest,
    ReceptionRedeemResponse,
)
from app.services.security import (
    authenticate_reception_pin,
    rate_limit_auth,
    rate_limit_redeem,
    require_reception_staff,
)

router = APIRouter(prefix="/api/reception", tags=["reception"])


@router.post(
    "/auth",
    response_model=ReceptionAuthResponse,
    dependencies=[Depends(rate_limit_auth.dependency())],
)
def login_reception_staff(req: ReceptionAuthRequest):
    """Authenticate reception staff with PIN and return a signed X-Reception-Token."""
    token = authenticate_reception_pin(req.staff_id, req.pin)
    return ReceptionAuthResponse(token=token, staff_id=req.staff_id, expires_in_seconds=8 * 3600)


@router.get("/image/{item_id}")
def get_private_original_image(
    item_id: str,
    _staff: dict = Depends(require_reception_staff),
):
    """Serve unredacted original photo ONLY to authenticated Reception Staff."""
    with db_session() as conn:
        row = conn.execute("SELECT image_path FROM found_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found.")

    filename = Path(row["image_path"]).name
    target = (PRIVATE_ORIGINALS_DIR / filename).resolve()
    if target.parent != PRIVATE_ORIGINALS_DIR.resolve() or not target.exists():
        raise HTTPException(status_code=404, detail="Original image file missing from private vault.")

    return FileResponse(
        path=str(target),
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@router.get("/pending-intake")
def list_pending_physical_intake(_staff: dict = Depends(require_reception_staff)):
    """List items reported online by finders awaiting physical drop-off & shelf/bin logging."""
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, title, category, brand, primary_color, location_found,
                   found_timestamp, finder_name, finder_contact, redacted_image_path,
                   status, shelf_bin, created_at
            FROM found_items
            WHERE status = 'REPORTED_BY_FINDER'
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/deposit")
def log_physical_deposit(
    req: ReceptionDepositRequest,
    staff: dict = Depends(require_reception_staff),
):
    """Transition custody: REPORTED_BY_FINDER -> DEPOSITED_AT_RECEPTION with shelf/bin location."""
    now_iso = datetime.now(timezone.utc).isoformat()
    staff_id = staff["staff_id"]
    with db_session() as conn:
        row = conn.execute("SELECT id, title, status FROM found_items WHERE id = ?", (req.item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Found item not found.")
        if row["status"] not in ("REPORTED_BY_FINDER", "OPEN", "DEPOSITED_AT_RECEPTION"):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot log physical deposit for item in status '{row['status']}'.",
            )

        conn.execute(
            """
            UPDATE found_items
            SET status = 'DEPOSITED_AT_RECEPTION', shelf_bin = ?, deposited_at = ?, deposited_by = ?
            WHERE id = ?
            """,
            (req.shelf_bin, now_iso, staff_id, req.item_id),
        )
        record_audit_log(
            conn,
            event_type="ITEM_DEPOSITED_AT_RECEPTION",
            item_id=req.item_id,
            reception_staff_id=staff_id,
            shelf_bin=req.shelf_bin,
            details={"notes": req.notes, "previous_status": row["status"]},
        )

    return {
        "success": True,
        "item_id": req.item_id,
        "status": "DEPOSITED_AT_RECEPTION",
        "shelf_bin": req.shelf_bin,
        "deposited_at": now_iso,
        "deposited_by": staff_id,
    }


@router.get("/claims")
def list_reception_claims(_staff: dict = Depends(require_reception_staff)):
    """List verified, handed-over, expired, and disputed claims for Reception Desk."""
    expire_stale_claims()
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT c.*, f.title AS item_title, f.category, f.location_found,
                   f.shelf_bin, f.redacted_image_path
            FROM claims c
            JOIN found_items f ON c.found_item_id = f.id
            ORDER BY
                CASE c.status
                    WHEN 'VERIFIED_FOR_PICKUP' THEN 0
                    WHEN 'DISPUTED' THEN 1
                    WHEN 'HANDED_OVER' THEN 2
                    ELSE 3
                END,
                c.verified_at DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/lookup/{code}", response_model=ReceptionLookupResponse)
def lookup_collection_code(
    code: str,
    _staff: dict = Depends(require_reception_staff),
):
    """Look up Collection Code for Reception review (unblurred photo endpoint, Q&A transcript, shelf/bin)."""
    expire_stale_claims()
    normalized = code.strip().upper()

    with db_session() as conn:
        row = conn.execute(
            """
            SELECT c.*, f.title AS item_title, f.category, f.brand, f.primary_color,
                   f.secondary_color, f.visible_details, f.hidden_verification_facts,
                   f.ocr_text, f.location_found, f.found_timestamp,
                   f.status AS item_status, f.shelf_bin, f.redacted_image_path,
                   vs.questions_json, vs.answers_json
            FROM claims c
            JOIN found_items f ON c.found_item_id = f.id
            LEFT JOIN verification_sessions vs ON c.verification_session_id = vs.id
            WHERE UPPER(c.collection_code) = ?
            """,
            (normalized,),
        ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"Collection Code '{normalized}' not found.")

    data = dict(row)
    transcript: list[dict[str, str]] = []
    try:
        qs = json.loads(data.get("questions_json") or "[]")
        ans_list = json.loads(data.get("answers_json") or "[]")
        ans_map = {a.get("question_id"): a.get("answer", "") for a in ans_list}
        for q in qs:
            transcript.append(
                {
                    "question": q.get("question", ""),
                    "answer": ans_map.get(q.get("id"), ""),
                }
            )
    except Exception:
        transcript = []

    return ReceptionLookupResponse(
        collection_code=data["collection_code"],
        status=data["status"],
        claimant_name=data["claimant_name"],
        claimant_email=data["claimant_email"],
        verified_at=data["verified_at"],
        expires_at=data.get("expires_at") or "",
        handed_over_at=data.get("handed_over_at"),
        handed_over_by=data.get("handed_over_by"),
        student_roll_no=data.get("student_roll_no") or "",
        pickup_instructions=data["pickup_instructions"],
        reception_notes=data.get("reception_notes", ""),
        dispute_reason=data.get("dispute_reason", ""),
        item_id=data["found_item_id"],
        item_title=data["item_title"],
        item_status=data["item_status"],
        shelf_bin=data.get("shelf_bin") or "Unassigned",
        category=data["category"],
        brand=data["brand"],
        primary_color=data["primary_color"],
        secondary_color=data["secondary_color"],
        visible_details=data["visible_details"],
        hidden_verification_facts=json.loads(data["hidden_verification_facts"]),
        ocr_text=data["ocr_text"],
        location_found=data["location_found"],
        found_timestamp=data["found_timestamp"],
        private_image_endpoint=f"/api/reception/image/{data['found_item_id']}",
        redacted_image_url=data["redacted_image_path"],
        qr_data_uri=data["qr_data_uri"],
        qa_transcript=transcript,
    )


@router.post(
    "/redeem",
    response_model=ReceptionRedeemResponse,
    dependencies=[Depends(rate_limit_redeem.dependency())],
)
def redeem_collection_code(
    req: ReceptionRedeemRequest,
    staff: dict = Depends(require_reception_staff),
):
    """Confirm physical handover at Reception after verifying Student ID / Roll Number and logging audit."""
    expire_stale_claims()

    if not req.id_verified:
        raise HTTPException(
            status_code=400,
            detail="Mandatory 'Student ID Verified' confirmation is required before handover.",
        )

    normalized = req.collection_code.strip().upper()
    now_iso = datetime.now(timezone.utc).isoformat()
    staff_id = staff["staff_id"]

    with db_session() as conn:
        row = conn.execute(
            """
            SELECT c.*, f.title AS item_title, f.shelf_bin
            FROM claims c
            JOIN found_items f ON c.found_item_id = f.id
            WHERE UPPER(c.collection_code) = ?
            """,
            (normalized,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Collection Code '{normalized}' not found.")

        claim = dict(row)
        if claim["status"] == "HANDED_OVER":
            raise HTTPException(
                status_code=409,
                detail=f"Collection Code {normalized} was already handed over on {claim['handed_over_at']}.",
            )
        if claim["status"] == "EXPIRED":
            raise HTTPException(
                status_code=410,
                detail=f"Collection Code {normalized} expired after 48 hours. Claimant must re-verify.",
            )
        if claim["status"] == "DISPUTED":
            raise HTTPException(
                status_code=409,
                detail=f"Collection Code {normalized} is currently flagged as DISPUTED.",
            )

        conn.execute(
            """
            UPDATE claims
            SET status = 'HANDED_OVER', student_roll_no = ?, handed_over_at = ?,
                handed_over_by = ?, reception_notes = ?
            WHERE id = ?
            """,
            (req.student_roll_no, now_iso, staff_id, req.notes.strip(), claim["id"]),
        )
        conn.execute(
            "UPDATE found_items SET status = 'HANDED_OVER' WHERE id = ?",
            (claim["found_item_id"],),
        )
        if claim.get("lost_report_id"):
            conn.execute(
                "UPDATE lost_reports SET status = 'CLOSED' WHERE id = ?",
                (claim["lost_report_id"],),
            )

        record_audit_log(
            conn,
            event_type="ITEM_HANDED_OVER",
            item_id=claim["found_item_id"],
            claim_id=claim["id"],
            collection_code=normalized,
            student_roll_no=req.student_roll_no,
            reception_staff_id=staff_id,
            shelf_bin=claim.get("shelf_bin", ""),
            details={"notes": req.notes.strip(), "id_verified": True, "claimant_name": claim["claimant_name"]},
        )

        conn.execute(
            """
            INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
            VALUES (?, 'CLAIMANT', ?, ?, ?, ?, 0, ?)
            """,
            (
                f"notif_{uuid.uuid4().hex[:10]}",
                f"Item Returned — {normalized}",
                f"'{claim['item_title']}' was handed over to {claim['claimant_name']} (Roll No: {req.student_roll_no}) at College Reception ({staff_id}).",
                claim["found_item_id"],
                normalized,
                now_iso,
            ),
        )

    return ReceptionRedeemResponse(
        success=True,
        collection_code=normalized,
        status="HANDED_OVER",
        student_roll_no=req.student_roll_no,
        handed_over_at=now_iso,
        handed_over_by=staff_id,
        message=f"Physical handover confirmed for {normalized} (Roll No: {req.student_roll_no}). Audit log recorded.",
    )


@router.post("/dispute")
def flag_dispute(
    req: ReceptionDisputeRequest,
    staff: dict = Depends(require_reception_staff),
):
    """Flag a physical mismatch or competing claim as DISPUTED for admin escalation."""
    now_iso = datetime.now(timezone.utc).isoformat()
    staff_id = staff["staff_id"]
    with db_session() as conn:
        item_row = conn.execute(
            "SELECT id, title, shelf_bin FROM found_items WHERE id = ?", (req.item_id,)
        ).fetchone()
        if not item_row:
            raise HTTPException(status_code=404, detail="Item not found.")

        conn.execute(
            "UPDATE found_items SET status = 'DISPUTED', dispute_reason = ? WHERE id = ?",
            (req.reason, req.item_id),
        )
        claim_id = None
        if req.collection_code:
            c_row = conn.execute(
                "SELECT id FROM claims WHERE UPPER(collection_code) = ?",
                (req.collection_code.strip().upper(),),
            ).fetchone()
            if c_row:
                claim_id = c_row["id"]
                conn.execute(
                    "UPDATE claims SET status = 'DISPUTED', dispute_reason = ? WHERE id = ?",
                    (req.reason, claim_id),
                )

        record_audit_log(
            conn,
            event_type="ITEM_DISPUTED",
            item_id=req.item_id,
            claim_id=claim_id,
            collection_code=req.collection_code,
            reception_staff_id=staff_id,
            shelf_bin=item_row["shelf_bin"],
            details={"reason": req.reason},
        )

        conn.execute(
            """
            INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
            VALUES (?, 'ADMIN', ?, ?, ?, ?, 0, ?)
            """,
            (
                f"notif_{uuid.uuid4().hex[:10]}",
                f"Dispute Escalated: {item_row['title']}",
                f"Reception staff ({staff_id}) flagged '{item_row['title']}' as DISPUTED: {req.reason}",
                req.item_id,
                req.collection_code,
                now_iso,
            ),
        )

    return {
        "success": True,
        "item_id": req.item_id,
        "status": "DISPUTED",
        "reason": req.reason,
    }


@router.get("/audit-logs")
def list_audit_logs(_staff: dict = Depends(require_reception_staff)):
    """Return immutable Reception custody & handover audit logs."""
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    return [dict(r) for r in rows]
