"""Lost-item reporting and rate-limited multimodal matching endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from app.agents.graph import run_match_workflow
from app.config import (
    CAMPUS_LOCATIONS,
    MATCH_SIMILARITY_THRESHOLD,
    PRIVATE_LOST_REFS_DIR,
    VALID_CATEGORIES,
)
from app.db import db_session, expire_stale_claims
from app.models import LostMatchCandidate, LostMatchResponse
from app.routers.found import row_to_public
from app.services.security import (
    normalize_claimant_key,
    rate_limit_match,
    validate_and_sanitize_image,
)

router = APIRouter(prefix="/api/lost", tags=["lost"])


@router.post(
    "/match",
    response_model=LostMatchResponse,
    dependencies=[Depends(rate_limit_match.dependency())],
)
async def report_lost_and_match(
    request: Request,
    claimant_name: str = Form(default="Student Claimant", max_length=100),
    claimant_email: str = Form(default="", max_length=120),
    description: str = Form(default="", max_length=800),
    category: str = Form(default="", max_length=40),
    location_lost: str = Form(default="Main Block", max_length=60),
    lost_timestamp: str = Form(default="", max_length=64),
    reference_photo: Optional[UploadFile] = File(default=None),
):
    """Submit a lost report (text, sanitized reference photo, or both) and run the Matcher Agent."""
    expire_stale_claims()

    if not description.strip() and reference_photo is None:
        raise HTTPException(
            status_code=400,
            detail="Provide either a text description or a reference photo (or both).",
        )
    if location_lost and location_lost not in CAMPUS_LOCATIONS:
        raise HTTPException(status_code=400, detail="Invalid campus location.")
    if category and category not in VALID_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid item category.")

    ref_path_str: Optional[str] = None
    if reference_photo is not None and reference_photo.filename:
        ref_path = await validate_and_sanitize_image(reference_photo, PRIVATE_LOST_REFS_DIR)
        ref_path_str = str(ref_path)

    client_ip = request.client.host if request.client else "unknown"
    result = run_match_workflow(
        {
            "claimant_name": claimant_name.strip() or "Student Claimant",
            "claimant_email": claimant_email.strip(),
            "claimant_key": normalize_claimant_key(claimant_name, claimant_email),
            "client_ip": client_ip,
            "description": description.strip(),
            "category": category.strip(),
            "location_lost": location_lost.strip() or "Main Block",
            "lost_timestamp": lost_timestamp.strip() or datetime.now(timezone.utc).isoformat(),
            "reference_image_path": ref_path_str,
        }
    )

    raw_candidates = result.get("match_candidates") or []
    candidates = [
        LostMatchCandidate(
            item=row_to_public(c["item"]),
            similarity_score=c["similarity_score"],
            vector_score=c["vector_score"],
            attribute_score=c["attribute_score"],
            location_score=c["location_score"],
            temporal_compatible=c["temporal_compatible"],
            match_reasons=c["match_reasons"],
            meets_threshold=c["meets_threshold"],
        )
        for c in raw_candidates
    ]

    matches_found = sum(1 for c in candidates if c.meets_threshold)
    return LostMatchResponse(
        report_id=result["lost_report_id"],
        threshold=MATCH_SIMILARITY_THRESHOLD,
        matches_found=matches_found,
        candidates=candidates,
        agent_trace=result.get("agent_trace") or [],
    )


@router.get("/reports")
def list_lost_reports():
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, claimant_name, description, category,
                   location_lost, lost_timestamp, status, created_at
            FROM lost_reports
            ORDER BY created_at DESC
            LIMIT 30
            """
        ).fetchall()
    return [dict(r) for r in rows]
