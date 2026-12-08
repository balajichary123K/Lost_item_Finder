"""Dashboard stats, public claims tracker, and notifications endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query

from app.db import db_session, expire_stale_claims, vector_store
from app.models import ClaimRecordPublic, StatsResponse
from app.services.embeddings import embedder
from app.services.vision import vision_mode

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats", response_model=StatsResponse)
def get_platform_stats():
    expire_stale_claims()
    with db_session() as conn:
        total_found = conn.execute("SELECT COUNT(*) FROM found_items").fetchone()[0]
        available_count = conn.execute(
            "SELECT COUNT(*) FROM found_items WHERE status IN ('REPORTED_BY_FINDER', 'DEPOSITED_AT_RECEPTION', 'OPEN')"
        ).fetchone()[0]
        deposited_at_reception = conn.execute(
            "SELECT COUNT(*) FROM found_items WHERE status = 'DEPOSITED_AT_RECEPTION'"
        ).fetchone()[0]
        matched_or_verified = conn.execute(
            "SELECT COUNT(*) FROM found_items WHERE status = 'VERIFIED_FOR_PICKUP'"
        ).fetchone()[0]
        returned_at_reception = conn.execute(
            "SELECT COUNT(*) FROM found_items WHERE status = 'HANDED_OVER'"
        ).fetchone()[0]
        disputed_count = conn.execute(
            "SELECT COUNT(*) FROM found_items WHERE status = 'DISPUTED'"
        ).fetchone()[0]
        open_lost_reports = conn.execute(
            "SELECT COUNT(*) FROM lost_reports WHERE status IN ('OPEN', 'MATCHED')"
        ).fetchone()[0]

    return StatsResponse(
        total_found=total_found,
        available_count=available_count,
        deposited_at_reception=deposited_at_reception,
        matched_or_verified=matched_or_verified,
        returned_at_reception=returned_at_reception,
        disputed_count=disputed_count,
        open_lost_reports=open_lost_reports,
        vector_backend=vector_store.backend_name,
        vision_mode=vision_mode(),
        embedding_mode=embedder.mode,
    )


@router.get("/claims", response_model=list[ClaimRecordPublic])
def list_claims(claimant: Optional[str] = Query(default=None, max_length=100)):
    """List verified/handed-over/expired claims for the My Claims & Collection Pass view."""
    expire_stale_claims()
    like = f"%{claimant.strip()}%" if (claimant and claimant.strip()) else None

    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT c.*, f.title AS item_title, f.category AS item_category,
                   f.location_found, f.shelf_bin, f.redacted_image_path AS redacted_image_url
            FROM claims c
            JOIN found_items f ON c.found_item_id = f.id
            WHERE (
                ? IS NULL
                OR c.claimant_name LIKE ?
                OR c.claimant_email LIKE ?
                OR c.collection_code LIKE ?
            )
            ORDER BY c.verified_at DESC
            """,
            (like, like, like, like),
        ).fetchall()

    return [
        ClaimRecordPublic(
            id=r["id"],
            collection_code=r["collection_code"],
            qr_data_uri=r["qr_data_uri"],
            found_item_id=r["found_item_id"],
            item_title=r["item_title"],
            item_category=r["item_category"],
            location_found=r["location_found"],
            shelf_bin=r["shelf_bin"] or "",
            redacted_image_url=r["redacted_image_url"],
            claimant_name=r["claimant_name"],
            claimant_email=r["claimant_email"],
            status=r["status"],
            pickup_instructions=r["pickup_instructions"],
            verified_at=r["verified_at"],
            expires_at=r["expires_at"] or "",
            handed_over_at=r["handed_over_at"],
            handed_over_by=r["handed_over_by"],
            student_roll_no=r["student_roll_no"] or "",
        )
        for r in rows
    ]


@router.get("/notifications")
def list_notifications(role: Optional[str] = Query(default=None, max_length=20)):
    role_filter = None if (not role or role == "ALL") else role.strip()
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT * FROM notifications
            WHERE (? IS NULL OR target_role IN (?, 'ALL'))
            ORDER BY created_at DESC
            LIMIT 25
            """,
            (role_filter, role_filter),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str):
    with db_session() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
    return {"ok": True}
