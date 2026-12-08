"""Intake Agent: VLM extraction, OpenCLIP embedding, private storage, redaction, and reverse-matching."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.agents.state import CampusLFState
from app.config import REDACTED_DIR
from app.db import db_session, record_audit_log, vector_store
from app.services.embeddings import embedder
from app.services.image_utils import create_redacted_preview
from app.services.matching import find_reverse_matches_for_found_item
from app.services.vision import extract_item_metadata


def intake_agent_node(state: CampusLFState) -> dict[str, Any]:
    trace = list(state.get("agent_trace") or [])
    raw_path = Path(state["raw_image_path"])
    item_id = f"found_{uuid.uuid4().hex[:10]}"
    now_iso = datetime.now(timezone.utc).isoformat()

    extracted = extract_item_metadata(
        image_path=raw_path,
        location_found=state.get("location_found", ""),
        finder_notes=state.get("finder_notes", ""),
        filename_hint=state.get("image_filename", raw_path.name),
    )
    trace.append(
        f"[Intake Agent] Extracted structured JSON via {extracted.extraction_source}: "
        f"category={extracted.category}, brand={extracted.brand}, color={extracted.primary_color}, "
        f"hidden_facts={len(extracted.hidden_verification_facts)}"
    )

    # Generate blurred/redacted preview image for public feed
    redacted_filename = f"redacted_{raw_path.stem}.jpg"
    redacted_path = REDACTED_DIR / redacted_filename
    create_redacted_preview(raw_path, redacted_path)
    trace.append(f"[Intake Agent] Generated redacted public preview ({redacted_filename}).")

    hint_text = (
        f"{extracted.title} {extracted.category} {extracted.brand} "
        f"{extracted.primary_color} {state.get('location_found', '')}"
    )
    embedding = embedder.embed_image(raw_path, hint_text=hint_text)
    trace.append(f"[Intake Agent] Computed 512-d multimodal embedding ({embedder.mode}).")

    found_ts = state.get("found_timestamp") or now_iso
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
        "location_found": state.get("location_found", "Main Block"),
        "found_timestamp": found_ts,
        "finder_name": state.get("finder_name") or "Campus Finder",
        "finder_contact": state.get("finder_contact") or "",
        # Private filename only — NEVER mounted publicly
        "image_path": raw_path.name,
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
            details={"category": extracted.category, "location_found": record["location_found"]},
        )

    vector_store.upsert_item(
        item_id=item_id,
        embedding=embedding,
        metadata={
            "category": extracted.category,
            "location_found": record["location_found"],
            "brand": extracted.brand,
            "primary_color": extracted.primary_color,
        },
    )

    reverse_matches = find_reverse_matches_for_found_item(record)
    if reverse_matches:
        with db_session() as conn:
            for rm in reverse_matches:
                conn.execute(
                    "UPDATE lost_reports SET status = 'MATCHED' WHERE id = ?",
                    (rm["lost_report_id"],),
                )
                conn.execute(
                    """
                    INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
                    VALUES (?, 'CLAIMANT', ?, ?, ?, NULL, 0, ?)
                    """,
                    (
                        f"notif_{uuid.uuid4().hex[:10]}",
                        "New Potential Match Found!",
                        f"Hi {rm['claimant_name']}, a newly reported {extracted.title} at {record['location_found']} "
                        f"matched your lost report ({int(rm['similarity_score'] * 100)}% confidence). Complete ownership verification to claim it.",
                        item_id,
                        now_iso,
                    ),
                )
        trace.append(
            f"[Intake Agent -> Matcher] Reverse-match alert triggered for {len(reverse_matches)} open lost report(s)!"
        )
    else:
        trace.append("[Intake Agent] Saved item (REPORTED_BY_FINDER); no open lost reports matched yet.")

    return {
        "extracted_metadata": extracted.model_dump(),
        "found_item": record,
        "found_item_id": item_id,
        "redacted_image_path": record["redacted_image_path"],
        "reverse_matches": reverse_matches,
        "agent_trace": trace,
    }
