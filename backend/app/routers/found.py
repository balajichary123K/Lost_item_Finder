"""Found-item endpoints: redacted feed, sanitized image preview, and Intake submission."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.agents.graph import run_intake_workflow
from app.config import CAMPUS_LOCATIONS, PRIVATE_ORIGINALS_DIR, REDACTED_DIR, VALID_CATEGORIES
from app.db import db_session, expire_stale_claims, record_audit_log, vector_store
from app.models import (
    ExtractedMetadata,
    FoundItemPublic,
    FoundItemSubmissionResponse,
)
from app.services.embeddings import embedder
from app.services.image_utils import create_redacted_preview, mask_ocr_text
from app.services.matching import find_reverse_matches_for_found_item
from app.services.security import rate_limit_found, validate_and_sanitize_image
from app.services.vision import extract_item_metadata

router = APIRouter(prefix="/api/found", tags=["found"])


def row_to_public(row: dict) -> FoundItemPublic:
    """Strictly project only public-safe fields (zero leakage of secrets, finder info, or private paths)."""
    return FoundItemPublic(
        id=row["id"],
        title=row["title"],
        category=row["category"],
        brand=row["brand"],
        primary_color=row["primary_color"],
        secondary_color=row["secondary_color"],
        visible_details=row["visible_details"],
        masked_ocr_text=row["masked_ocr_text"],
        location_found=row["location_found"],
        found_timestamp=row["found_timestamp"],
        redacted_image_url=row["redacted_image_path"],
        status=row["status"],
        shelf_bin=row.get("shelf_bin", ""),
        created_at=row["created_at"],
    )


@router.get("", response_model=list[FoundItemPublic])
def list_found_items(
    status: Optional[str] = Query(default=None, max_length=40),
    category: Optional[str] = Query(default=None, max_length=40),
    search: Optional[str] = Query(default=None, max_length=100),
):
    """Return redacted found-item cards using 100% static parameterized SQL."""
    expire_stale_claims()

    status_filter = None if (not status or status == "ALL") else status.strip()
    category_filter = None if (not category or category == "ALL") else category.strip()
    search_like = f"%{search.strip()}%" if (search and search.strip()) else None

    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT * FROM found_items
            WHERE (? IS NULL OR status = ?)
              AND (? IS NULL OR category = ?)
              AND (
                    ? IS NULL
                    OR title LIKE ?
                    OR visible_details LIKE ?
                    OR brand LIKE ?
                    OR location_found LIKE ?
                  )
            ORDER BY created_at DESC
            """,
            (
                status_filter,
                status_filter,
                category_filter,
                category_filter,
                search_like,
                search_like,
                search_like,
                search_like,
                search_like,
            ),
        ).fetchall()

    return [row_to_public(dict(r)) for r in rows]


@router.post(
    "/preview",
    response_model=ExtractedMetadata,
    dependencies=[Depends(rate_limit_found.dependency())],
)
async def preview_found_item_extraction(
    photo: UploadFile = File(...),
    location_found: str = Form(default="Main Block", max_length=60),
    finder_notes: str = Form(default="", max_length=500),
):
    """Validate image, strip EXIF/GPS, and run Gemini 2.5 Flash extraction before saving."""
    tmp_path = await validate_and_sanitize_image(photo, PRIVATE_ORIGINALS_DIR)
    try:
        return extract_item_metadata(
            image_path=tmp_path,
            location_found=location_found,
            finder_notes=finder_notes,
            filename_hint="",
        )
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@router.post(
    "",
    response_model=FoundItemSubmissionResponse,
    dependencies=[Depends(rate_limit_found.dependency())],
)
async def submit_found_item(
    photo: UploadFile = File(...),
    location_found: str = Form(..., max_length=60),
    found_timestamp: str = Form(default="", max_length=64),
    finder_name: str = Form(default="Campus Finder", max_length=100),
    finder_contact: str = Form(default="", max_length=120),
    finder_notes: str = Form(default="", max_length=500),
    override_title: Optional[str] = Form(default=None, max_length=120),
    override_category: Optional[str] = Form(default=None, max_length=40),
    override_brand: Optional[str] = Form(default=None, max_length=60),
    override_primary_color: Optional[str] = Form(default=None, max_length=40),
    override_visible_details: Optional[str] = Form(default=None, max_length=600),
    override_hidden_facts_json: Optional[str] = Form(default=None, max_length=1500),
    override_ocr_text: Optional[str] = Form(default=None, max_length=400),
):
    """Validate & sanitize photo into private storage and run Intake Agent (REPORTED_BY_FINDER)."""
    if location_found not in CAMPUS_LOCATIONS:
        raise HTTPException(status_code=400, detail="Invalid campus location selected.")
    if override_category and override_category.strip() and override_category.strip() not in VALID_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid item category.")

    saved_path = await validate_and_sanitize_image(photo, PRIVATE_ORIGINALS_DIR)

    has_overrides = any(
        v is not None and str(v).strip() != ""
        for v in (
            override_title,
            override_category,
            override_brand,
            override_primary_color,
            override_visible_details,
            override_hidden_facts_json,
            override_ocr_text,
        )
    )

    if not has_overrides:
        result = run_intake_workflow(
            {
                "raw_image_path": str(saved_path),
                "image_filename": saved_path.name,
                "location_found": location_found,
                "found_timestamp": found_timestamp or datetime.now(timezone.utc).isoformat(),
                "finder_name": finder_name,
                "finder_contact": finder_contact,
                "finder_notes": finder_notes,
            }
        )
        return FoundItemSubmissionResponse(
            item=row_to_public(result["found_item"]),
            extracted=ExtractedMetadata(**result["extracted_metadata"]),
            reverse_matches=result.get("reverse_matches") or [],
            agent_trace=result.get("agent_trace") or [],
        )

    base_meta = extract_item_metadata(
        image_path=saved_path,
        location_found=location_found,
        finder_notes=finder_notes,
        filename_hint="",
    )
    hidden_facts = base_meta.hidden_verification_facts
    if override_hidden_facts_json:
        try:
            parsed = json.loads(override_hidden_facts_json)
            if isinstance(parsed, list) and parsed:
                hidden_facts = [str(x).strip()[:200] for x in parsed if str(x).strip()][:6]
        except Exception:
            pass

    ocr_text = override_ocr_text.strip()[:400] if override_ocr_text is not None else base_meta.ocr_text
    extracted = ExtractedMetadata(
        title=(override_title or base_meta.title).strip()[:120],
        category=(override_category or base_meta.category).strip()[:40],
        brand=(override_brand or base_meta.brand).strip()[:60],
        primary_color=(override_primary_color or base_meta.primary_color).strip()[:40],
        secondary_color=base_meta.secondary_color,
        visible_details=(override_visible_details or base_meta.visible_details).strip()[:600],
        hidden_verification_facts=hidden_facts,
        ocr_text=ocr_text,
        masked_ocr_text=mask_ocr_text(ocr_text),
        extraction_source=f"{base_meta.extraction_source}+reviewed",
    )

    item_id = f"found_{uuid.uuid4().hex[:10]}"
    now_iso = datetime.now(timezone.utc).isoformat()
    redacted_filename = f"redacted_{saved_path.stem}.jpg"
    create_redacted_preview(saved_path, REDACTED_DIR / redacted_filename)

    hint_text = (
        f"{extracted.title} {extracted.category} {extracted.brand} "
        f"{extracted.primary_color} {extracted.visible_details}"
    )
    embedding = embedder.embed_image(saved_path, hint_text=hint_text)

    record = {
        "id": item_id,
        "title": extracted.title,
        "category": extracted.category,
        "brand": extracted.brand,
        "primary_color": extracted.primary_color,
        "secondary_color": extracted.secondary_color,
        "visible_details": extracted.visible_details,
        "hidden_verification_facts": json.dumps(extracted.hidden_verification_facts),
        "ocr_text": extracted.ocr_text,
        "masked_ocr_text": extracted.masked_ocr_text,
        "location_found": location_found,
        "found_timestamp": found_timestamp or now_iso,
        "finder_name": finder_name or "Campus Finder",
        "finder_contact": finder_contact or "",
        "image_path": saved_path.name,
        "redacted_image_path": f"/redacted/{redacted_filename}",
        "embedding_json": json.dumps(embedding),
        "status": "REPORTED_BY_FINDER",
        "shelf_bin": "",
        "created_at": now_iso,
    }

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO found_items (
                id, title, category, brand, primary_color, secondary_color,
                visible_details, hidden_verification_facts, ocr_text, masked_ocr_text,
                location_found, found_timestamp, finder_name, finder_contact,
                image_path, redacted_image_path, embedding_json, status, shelf_bin, created_at
            ) VALUES (
                :id, :title, :category, :brand, :primary_color, :secondary_color,
                :visible_details, :hidden_verification_facts, :ocr_text, :masked_ocr_text,
                :location_found, :found_timestamp, :finder_name, :finder_contact,
                :image_path, :redacted_image_path, :embedding_json, :status, :shelf_bin, :created_at
            )
            """,
            record,
        )
        record_audit_log(
            conn,
            event_type="ITEM_REPORTED_BY_FINDER",
            item_id=item_id,
            details={"category": extracted.category, "location_found": location_found},
        )

    vector_store.upsert_item(
        item_id=item_id,
        embedding=embedding,
        metadata={
            "category": extracted.category,
            "location_found": location_found,
            "brand": extracted.brand,
            "primary_color": extracted.primary_color,
        },
    )

    reverse_matches = find_reverse_matches_for_found_item(record)
    if reverse_matches:
        with db_session() as conn:
            for rm in reverse_matches:
                conn.execute("UPDATE lost_reports SET status = 'MATCHED' WHERE id = ?", (rm["lost_report_id"],))
                conn.execute(
                    """
                    INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
                    VALUES (?, 'CLAIMANT', ?, ?, ?, NULL, 0, ?)
                    """,
                    (
                        f"notif_{uuid.uuid4().hex[:10]}",
                        "New Potential Match Found!",
                        f"Hi {rm['claimant_name']}, a newly reported {extracted.title} at {location_found} "
                        f"matched your lost report ({int(rm['similarity_score'] * 100)}% confidence).",
                        item_id,
                        now_iso,
                    ),
                )

    trace = [
        f"[Intake Agent] Saved sanitized upload to private vault ({extracted.category}, {extracted.brand}).",
        f"[Intake Agent] Generated redacted preview and 512-d embedding ({embedder.mode}).",
        f"[Intake Agent -> Matcher] Reverse-matched {len(reverse_matches)} open lost report(s).",
    ]
    return FoundItemSubmissionResponse(
        item=row_to_public(record),
        extracted=extracted,
        reverse_matches=reverse_matches,
        agent_trace=trace,
    )
