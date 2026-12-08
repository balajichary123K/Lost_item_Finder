"""Matcher Agent: temporal filtering, campus proximity, OpenCLIP vector search & attribute scoring."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.agents.state import CampusLFState
from app.db import db_session
from app.services.matching import find_matching_found_items


def matcher_agent_node(state: CampusLFState) -> dict[str, Any]:
    trace = list(state.get("agent_trace") or [])
    report_id = state.get("lost_report_id") or f"lost_{uuid.uuid4().hex[:10]}"
    now_iso = datetime.now(timezone.utc).isoformat()
    lost_ts = state.get("lost_timestamp") or now_iso

    ref_img_str = state.get("reference_image_path")
    ref_img_path = Path(ref_img_str) if ref_img_str else None

    candidates, query_vec = find_matching_found_items(
        description=state.get("description", ""),
        category=state.get("category", ""),
        location_lost=state.get("location_lost", ""),
        lost_timestamp=lost_ts,
        reference_image_path=ref_img_path,
    )

    high_confidence = [c for c in candidates if c["meets_threshold"]]
    report_status = "MATCHED" if high_confidence else "OPEN"

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO lost_reports (
                id, claimant_name, claimant_email, description, category,
                location_lost, lost_timestamp, reference_image_path, embedding_json, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_id,
                state.get("claimant_name") or "Student Claimant",
                state.get("claimant_email") or "",
                state.get("description", ""),
                state.get("category", ""),
                state.get("location_lost", "Main Block"),
                lost_ts,
                ref_img_path.name if ref_img_path else None,
                json.dumps(query_vec),
                report_status,
                now_iso,
            ),
        )

    mode_label = "image+text" if ref_img_path else "text-to-image"
    trace.append(
        f"[Matcher Agent] Ran calibrated {mode_label} OpenCLIP + temporal/proximity search: "
        f"{len(candidates)} candidate(s) evaluated, {len(high_confidence)} >= 0.72 threshold."
    )

    return {
        "lost_report_id": report_id,
        "match_candidates": candidates,
        "agent_trace": trace,
    }
