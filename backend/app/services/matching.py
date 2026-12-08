"""Calibrated multimodal matching engine: temporal, proximity, OpenCLIP, and attribute scoring."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from app.config import CLAIMABLE_STATUSES, MATCH_SIMILARITY_THRESHOLD, location_proximity_score
from app.db import db_session, vector_store
from app.services.embeddings import embedder


def _parse_dt(ts: str) -> Optional[datetime]:
    if not ts:
        return None
    try:
        cleaned = ts.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def is_temporally_compatible(found_timestamp: str, lost_timestamp: str) -> bool:
    """Enforce found_time >= lost_time - 2 hours."""
    f_dt = _parse_dt(found_timestamp)
    l_dt = _parse_dt(lost_timestamp)
    if f_dt is None or l_dt is None:
        return True
    return f_dt >= (l_dt - timedelta(hours=2))


def calibrate_clip_score(raw_cosine: float, *, is_image_query: bool) -> float:
    """Calibrate raw OpenCLIP cosine separately for text-to-image (0.22-0.36) vs image-to-image (0.70-0.92)."""
    if "openclip" in embedder.mode:
        if is_image_query:
            # OpenCLIP image-to-image true matches sit in [0.70, 0.92]
            return max(0.0, min(1.0, (raw_cosine - 0.55) / (0.92 - 0.55)))
        # OpenCLIP text-to-image true matches sit in [0.22, 0.36], with soft ramp from 0.15
        return max(0.0, min(1.0, (raw_cosine - 0.15) / (0.34 - 0.15)))

    # Local fallback embedding calibration
    if is_image_query:
        return max(0.0, min(1.0, raw_cosine))
    return max(0.0, min(1.0, raw_cosine * 1.75))


def _attribute_similarity(
    item: dict[str, Any],
    description: str,
    category: str,
) -> tuple[float, list[str]]:
    reasons: list[str] = []
    desc_lower = (description or "").lower()
    cat_lower = (category or "").strip().lower()
    item_cat = (item.get("category") or "").lower()

    score = 0.0
    if cat_lower:
        if cat_lower == item_cat:
            score += 0.35
            reasons.append(f"Category match: {item['category']}")
        elif cat_lower in item_cat or item_cat in cat_lower:
            score += 0.22
    else:
        if item_cat and any(w in desc_lower for w in item_cat.split()):
            score += 0.30
            reasons.append(f"Category keyword match: {item['category']}")

    p_col = (item.get("primary_color") or "").lower()
    s_col = (item.get("secondary_color") or "").lower()
    if p_col and p_col != "unknown" and p_col in desc_lower:
        score += 0.25
        reasons.append(f"Color match: {item['primary_color']}")
    elif s_col and s_col != "none" and s_col in desc_lower:
        score += 0.15
        reasons.append(f"Secondary color match: {item['secondary_color']}")

    brand = (item.get("brand") or "").lower()
    if brand and brand != "unknown":
        if brand in desc_lower:
            score += 0.20
            reasons.append(f"Brand match: {item['brand']}")
    else:
        # Don't penalize items with Unknown brand when evaluating attribute overlap
        score += 0.10

    item_text = f"{item.get('title', '')} {item.get('visible_details', '')}".lower()
    stop = {
        "the", "and", "with", "near", "found", "campus", "item", "standard",
        "private", "redacted", "pending", "verification", "general", "exterior", "matches",
    }
    item_tokens = {t for t in re.findall(r"[a-z0-9]{3,}", item_text) if t not in stop}
    desc_tokens = {t for t in re.findall(r"[a-z0-9]{3,}", desc_lower) if t not in stop}
    if item_tokens and desc_tokens:
        overlap = item_tokens & desc_tokens
        if overlap:
            ratio = min(1.0, len(overlap) / max(1, min(len(desc_tokens), 4)))
            score += 0.20 * ratio
            reasons.append(f"Keywords: {', '.join(sorted(overlap)[:3])}")

    return min(1.0, score), reasons


def build_query_embedding(
    description: str = "",
    category: str = "",
    reference_image_path: Optional[Path] = None,
) -> list[float]:
    """Compute image-to-image, text-to-image, or blended OpenCLIP query embedding."""
    text_query = f"{category} {description}".strip()
    img_vec = None
    txt_vec = None

    if reference_image_path and reference_image_path.exists():
        img_vec = np.asarray(
            embedder.embed_image(reference_image_path, hint_text=text_query),
            dtype=np.float32,
        )
    if text_query:
        txt_vec = np.asarray(embedder.embed_text(text_query), dtype=np.float32)

    if img_vec is not None and txt_vec is not None:
        blended = 0.68 * img_vec + 0.32 * txt_vec
    elif img_vec is not None:
        blended = img_vec
    elif txt_vec is not None:
        blended = txt_vec
    else:
        blended = np.zeros(512, dtype=np.float32)

    norm = float(np.linalg.norm(blended))
    if norm > 0:
        blended = blended / norm
    return blended.tolist()


def find_matching_found_items(
    *,
    description: str = "",
    category: str = "",
    location_lost: str = "",
    lost_timestamp: str = "",
    reference_image_path: Optional[Path] = None,
    top_k: int = 8,
) -> tuple[list[dict[str, Any]], list[float]]:
    """Search claimable found items using temporal filter + calibrated OpenCLIP + attributes + proximity."""
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT * FROM found_items
            WHERE status IN (?, ?, ?)
            """,
            CLAIMABLE_STATUSES,
        ).fetchall()
    items = [dict(r) for r in rows]

    compatible_items = [
        it for it in items if is_temporally_compatible(it["found_timestamp"], lost_timestamp)
    ]
    query_vec = build_query_embedding(
        description=description,
        category=category,
        reference_image_path=reference_image_path,
    )

    if not compatible_items:
        return [], query_vec

    candidate_ids = [it["id"] for it in compatible_items]
    vec_scores_list = vector_store.query_similar(
        query_embedding=query_vec,
        candidate_ids=candidate_ids,
        top_k=len(candidate_ids),
    )
    vec_score_map = dict(vec_scores_list)

    has_ref_image = bool(reference_image_path is not None and reference_image_path.exists())
    scored_candidates: list[dict[str, Any]] = []
    for it in compatible_items:
        raw_vec = float(vec_score_map.get(it["id"], 0.0))
        norm_vec = calibrate_clip_score(raw_vec, is_image_query=has_ref_image)

        attr_score, reasons = _attribute_similarity(it, description=description, category=category)
        loc_score = location_proximity_score(it["location_found"], location_lost)
        if loc_score >= 0.78:
            reasons.append(f"Location proximity: {it['location_found']} ↔ {location_lost}")

        if has_ref_image and not description.strip():
            combined = 0.78 * norm_vec + 0.22 * loc_score
        elif has_ref_image:
            combined = 0.52 * norm_vec + 0.30 * attr_score + 0.18 * loc_score
        else:
            # Text-only report: balanced calibrated text-to-image + JSON attributes + location
            combined = 0.44 * norm_vec + 0.38 * attr_score + 0.18 * loc_score

        combined = round(min(1.0, combined), 3)
        scored_candidates.append(
            {
                "item": it,
                "similarity_score": combined,
                "vector_score": round(norm_vec, 3),
                "attribute_score": round(attr_score, 3),
                "location_score": round(loc_score, 3),
                "temporal_compatible": True,
                "match_reasons": reasons or ["Visual/semantic feature similarity"],
                "meets_threshold": combined >= MATCH_SIMILARITY_THRESHOLD,
            }
        )

    scored_candidates.sort(key=lambda c: c["similarity_score"], reverse=True)
    return scored_candidates[:top_k], query_vec


def find_reverse_matches_for_found_item(found_item: dict[str, Any]) -> list[dict[str, Any]]:
    """When a new found item is logged, check all OPEN lost reports for matches >= threshold."""
    with db_session() as conn:
        reports = conn.execute("SELECT * FROM lost_reports WHERE status = 'OPEN'").fetchall()

    if not reports:
        return []

    found_vec = np.asarray(json.loads(found_item["embedding_json"]), dtype=np.float32)
    f_norm = float(np.linalg.norm(found_vec))
    if f_norm > 0:
        found_vec = found_vec / f_norm

    matches: list[dict[str, Any]] = []
    for rep_row in reports:
        rep = dict(rep_row)
        if not is_temporally_compatible(found_item["found_timestamp"], rep["lost_timestamp"]):
            continue

        raw_vec = 0.0
        if rep.get("embedding_json"):
            q_vec = np.asarray(json.loads(rep["embedding_json"]), dtype=np.float32)
            q_norm = float(np.linalg.norm(q_vec))
            if q_norm > 0 and q_vec.shape == found_vec.shape:
                raw_vec = max(0.0, float(np.dot(found_vec, q_vec / q_norm)))

        has_ref_img = bool(rep.get("reference_image_path"))
        norm_vec = calibrate_clip_score(raw_vec, is_image_query=has_ref_img)

        attr_score, reasons = _attribute_similarity(
            found_item,
            description=rep.get("description", ""),
            category=rep.get("category", ""),
        )
        loc_score = location_proximity_score(found_item["location_found"], rep["location_lost"])
        combined = round(min(1.0, 0.44 * norm_vec + 0.38 * attr_score + 0.18 * loc_score), 3)

        if combined >= MATCH_SIMILARITY_THRESHOLD:
            matches.append(
                {
                    "lost_report_id": rep["id"],
                    "claimant_name": rep["claimant_name"],
                    "claimant_email": rep["claimant_email"],
                    "similarity_score": combined,
                    "reasons": reasons,
                }
            )
    return matches
