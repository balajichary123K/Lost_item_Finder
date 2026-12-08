"""Recovery Coordinator Agent: REC-XXXX-XXXX code, 48h expiry, QR badge, and Reception handover alerts."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.state import CampusLFState
from app.config import CLAIMABLE_STATUSES, CLAIM_EXPIRY_HOURS
from app.db import db_session, record_audit_log
from app.services.qr_utils import generate_collection_code, generate_qr_data_uri
from app.services.security import normalize_claimant_key


def recovery_coordinator_node(state: CampusLFState) -> dict[str, Any]:
    trace = list(state.get("agent_trace") or [])
    if not state.get("verification_passed"):
        trace.append("[Recovery Coordinator] Skipped because ownership verification did not pass.")
        return {"claim_record": None, "agent_trace": trace}

    session_id = state["session_id"]
    found_item_id = state["found_item_id"]
    claimant_name = state.get("claimant_name") or "Student Claimant"
    claimant_email = state.get("claimant_email") or ""
    claimant_key = state.get("claimant_key") or normalize_claimant_key(claimant_name, claimant_email)
    lost_report_id = state.get("lost_report_id")

    with db_session() as conn:
        item_row = conn.execute("SELECT * FROM found_items WHERE id = ?", (found_item_id,)).fetchone()
        if not item_row:
            raise ValueError(f"Found item {found_item_id} not found.")
        item = dict(item_row)

        if item["status"] not in CLAIMABLE_STATUSES:
            raise ValueError(f"Item is no longer claimable (status={item['status']}).")

        existing_active = conn.execute(
            "SELECT collection_code FROM claims WHERE found_item_id = ? AND status = 'VERIFIED_FOR_PICKUP'",
            (found_item_id,),
        ).fetchone()
        if existing_active:
            raise ValueError("An active verified claim already exists for this item.")

        code = generate_collection_code()
        while conn.execute("SELECT 1 FROM claims WHERE collection_code = ?", (code,)).fetchone():
            code = generate_collection_code()

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        expires_iso = (now_dt + timedelta(hours=CLAIM_EXPIRY_HOURS)).isoformat()

        claim_id = f"clm_{uuid.uuid4().hex[:10]}"
        qr_payload = {
            "collection_code": code,
            "item_id": found_item_id,
            "claim_id": claim_id,
            "claimant": claimant_name,
            "expires_at": expires_iso,
            "desk": "College Reception",
        }
        qr_data_uri = generate_qr_data_uri(qr_payload)

        shelf_note = f" (Shelf/Bin: {item['shelf_bin']})" if item.get("shelf_bin") else ""
        pickup_instructions = (
            f"Present Collection Code {code} and your College Roll Number / Student ID "
            f"at the College Reception / Security Desk (Main Block Ground Floor){shelf_note} within 48 hours. "
            f"Unclaimed passes expire automatically after 48 hours."
        )

        conn.execute(
            """
            INSERT INTO claims (
                id, collection_code, qr_data_uri, found_item_id, lost_report_id,
                verification_session_id, claimant_name, claimant_email, claimant_key,
                student_roll_no, status, pickup_instructions, reception_notes, dispute_reason,
                verified_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', 'VERIFIED_FOR_PICKUP', ?, '', '', ?, ?)
            """,
            (
                claim_id,
                code,
                qr_data_uri,
                found_item_id,
                lost_report_id,
                session_id,
                claimant_name,
                claimant_email,
                claimant_key,
                pickup_instructions,
                now_iso,
                expires_iso,
            ),
        )

        conn.execute(
            "UPDATE found_items SET status = 'VERIFIED_FOR_PICKUP' WHERE id = ?",
            (found_item_id,),
        )
        if lost_report_id:
            conn.execute(
                "UPDATE lost_reports SET status = 'VERIFIED' WHERE id = ?",
                (lost_report_id,),
            )

        conn.execute(
            """
            INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
            VALUES (?, 'CLAIMANT', ?, ?, ?, ?, 0, ?)
            """,
            (
                f"notif_{uuid.uuid4().hex[:10]}",
                f"Claim Approved — Code {code}",
                f"Your ownership of '{item['title']}' is verified! Present {code} + Student ID at College Reception within 48 hours.",
                found_item_id,
                code,
                now_iso,
            ),
        )

        conn.execute(
            """
            INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
            VALUES (?, 'RECEPTION', ?, ?, ?, ?, 0, ?)
            """,
            (
                f"notif_{uuid.uuid4().hex[:10]}",
                f"Reception Handover Authorized: {code}",
                f"Hold '{item['title']}'{shelf_note} for {claimant_name} (Code {code}, expires in 48h). Verify Student Roll No before handover.",
                found_item_id,
                code,
                now_iso,
            ),
        )

        record_audit_log(
            conn,
            event_type="CLAIM_AUTHORIZED_FOR_PICKUP",
            item_id=found_item_id,
            claim_id=claim_id,
            collection_code=code,
            shelf_bin=item.get("shelf_bin", ""),
            details={"claimant_name": claimant_name, "expires_at": expires_iso},
        )

    claim_record = {
        "id": claim_id,
        "collection_code": code,
        "qr_data_uri": qr_data_uri,
        "found_item_id": found_item_id,
        "item_title": item["title"],
        "item_category": item["category"],
        "location_found": item["location_found"],
        "shelf_bin": item.get("shelf_bin", ""),
        "redacted_image_url": item["redacted_image_path"],
        "claimant_name": claimant_name,
        "claimant_email": claimant_email,
        "status": "VERIFIED_FOR_PICKUP",
        "pickup_instructions": pickup_instructions,
        "verified_at": now_iso,
        "expires_at": expires_iso,
        "handed_over_at": None,
        "handed_over_by": None,
        "student_roll_no": "",
    }

    trace.append(
        f"[Recovery Coordinator] Issued high-entropy code {code} (48h TTL), generated QR badge, "
        f"set status=VERIFIED_FOR_PICKUP, and logged audit record."
    )

    return {
        "claim_record": claim_record,
        "agent_trace": trace,
    }
