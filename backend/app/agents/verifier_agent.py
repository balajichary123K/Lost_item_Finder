"""Verification Agent: anti-brute-force, prompt-injection-hardened Q&A, and admin abuse alerts."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.agents.state import CampusLFState
from app.config import HIGH_VALUE_CATEGORIES, MAX_VERIFY_ATTEMPTS_PER_ITEM
from app.db import db_session, record_audit_log
from app.services.security import normalize_claimant_key
from app.services.vision import evaluate_verification_answers, generate_verification_questions


def verifier_generate_node(state: CampusLFState) -> dict[str, Any]:
    """Generate 2-3 targeted zero-hint security questions and pause for human answers."""
    trace = list(state.get("agent_trace") or [])
    found_item_id = state["found_item_id"]
    claimant_name = state.get("claimant_name") or "Student Claimant"
    claimant_email = state.get("claimant_email") or ""
    claimant_key = state.get("claimant_key") or normalize_claimant_key(claimant_name, claimant_email)
    client_ip = state.get("client_ip") or "unknown"

    with db_session() as conn:
        row = conn.execute("SELECT * FROM found_items WHERE id = ?", (found_item_id,)).fetchone()
        if not row:
            raise ValueError(f"Found item {found_item_id} not found.")
        item = dict(row)

        used_attempts = conn.execute(
            """
            SELECT COUNT(*) FROM verification_sessions
            WHERE found_item_id = ? AND (claimant_key = ? OR (client_ip != 'unknown' AND client_ip = ?))
              AND status IN ('FAILED', 'LOCKED')
            """,
            (found_item_id, claimant_key, client_ip),
        ).fetchone()[0]

    questions = generate_verification_questions(
        item=item,
        claimant_description=state.get("description", ""),
    )

    session_id = state.get("session_id") or f"ver_{uuid.uuid4().hex[:10]}"
    thread_id = state.get("langgraph_thread_id") or session_id
    now_iso = datetime.now(timezone.utc).isoformat()
    attempts_remaining = max(0, MAX_VERIFY_ATTEMPTS_PER_ITEM - used_attempts)

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO verification_sessions (
                id, found_item_id, lost_report_id, claimant_name, claimant_email,
                claimant_key, client_ip, questions_json, passed, locked, attempts,
                langgraph_thread_id, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, 'AWAITING_ANSWERS', ?)
            """,
            (
                session_id,
                found_item_id,
                state.get("lost_report_id"),
                claimant_name,
                claimant_email,
                claimant_key,
                client_ip,
                json.dumps(questions),
                thread_id,
                now_iso,
            ),
        )

    trace.append(
        f"[Verification Agent] Generated {len(questions)} zero-hint security question(s) "
        f"(attempts remaining for item: {attempts_remaining}); awaiting claimant answers."
    )

    return {
        "session_id": session_id,
        "langgraph_thread_id": thread_id,
        "claimant_key": claimant_key,
        "found_item": item,
        "verification_questions": questions,
        "attempts_remaining": attempts_remaining,
        "agent_trace": trace,
    }


def verifier_evaluate_node(state: CampusLFState) -> dict[str, Any]:
    """Evaluate claimant answers semantically; lock session on failure and alert admin on multi-item abuse."""
    trace = list(state.get("agent_trace") or [])
    session_id = state["session_id"]
    answers = state.get("claimant_answers") or []

    with db_session() as conn:
        sess_row = conn.execute(
            "SELECT * FROM verification_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not sess_row:
            raise ValueError(f"Verification session {session_id} not found.")
        sess = dict(sess_row)
        item_row = conn.execute(
            "SELECT * FROM found_items WHERE id = ?", (sess["found_item_id"],)
        ).fetchone()
        if not item_row:
            raise ValueError(f"Found item {sess['found_item_id']} not found.")
        item = dict(item_row)

    questions = json.loads(sess["questions_json"])
    result = evaluate_verification_answers(item=item, questions=questions, answers=answers)
    passed = bool(result["passed"])
    score = float(result["score"])
    feedback = str(result["feedback"])
    injection_detected = bool(result.get("injection_detected", False))

    now_iso = datetime.now(timezone.utc).isoformat()
    claimant_key = sess.get("claimant_key") or normalize_claimant_key(
        sess["claimant_name"], sess["claimant_email"]
    )
    client_ip = sess.get("client_ip") or "unknown"

    with db_session() as conn:
        # Lock failed sessions immediately so a failed session cannot be replayed
        session_locked = not passed
        new_status = "PASSED" if passed else ("LOCKED" if session_locked else "FAILED")
        conn.execute(
            """
            UPDATE verification_sessions
            SET answers_json = ?, evaluation_json = ?, passed = ?, locked = ?, attempts = attempts + 1,
                status = ?
            WHERE id = ?
            """,
            (
                json.dumps(answers),
                json.dumps(result),
                1 if passed else 0,
                1 if session_locked else 0,
                new_status,
                session_id,
            ),
        )

        failed_for_item = conn.execute(
            """
            SELECT COUNT(*) FROM verification_sessions
            WHERE found_item_id = ? AND (claimant_key = ? OR (client_ip != 'unknown' AND client_ip = ?))
              AND status IN ('FAILED', 'LOCKED')
            """,
            (item["id"], claimant_key, client_ip),
        ).fetchone()[0]
        attempts_remaining = max(0, MAX_VERIFY_ATTEMPTS_PER_ITEM - failed_for_item)

        record_audit_log(
            conn,
            event_type="VERIFICATION_PASSED" if passed else "VERIFICATION_FAILED",
            item_id=item["id"],
            details={
                "session_id": session_id,
                "claimant_name": sess["claimant_name"],
                "score": score,
                "injection_detected": injection_detected,
                "attempts_remaining": attempts_remaining,
            },
        )

        # Alert Admin / Reception if prompt injection or repeated failed attempts across high-value items
        if not passed:
            high_val_failures = conn.execute(
                """
                SELECT COUNT(DISTINCT vs.found_item_id)
                FROM verification_sessions vs
                JOIN found_items fi ON vs.found_item_id = fi.id
                WHERE (vs.claimant_key = ? OR (vs.client_ip != 'unknown' AND vs.client_ip = ?))
                  AND vs.status IN ('FAILED', 'LOCKED')
                  AND fi.category IN ('ID Card', 'Electronics', 'Wallet')
                """,
                (claimant_key, client_ip),
            ).fetchone()[0]

            if injection_detected or high_val_failures >= 2 or (failed_for_item >= MAX_VERIFY_ATTEMPTS_PER_ITEM and item["category"] in HIGH_VALUE_CATEGORIES):
                reason_tag = "Prompt Injection Attempt" if injection_detected else "Repeated High-Value Verification Failures"
                conn.execute(
                    """
                    INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
                    VALUES (?, 'ADMIN', ?, ?, ?, NULL, 0, ?)
                    """,
                    (
                        f"notif_{uuid.uuid4().hex[:10]}",
                        f"Security Alert: {reason_tag}",
                        f"Claimant '{sess['claimant_name']}' (IP {client_ip}) triggered {reason_tag} on '{item['title']}' ({item['category']}). Account/session locked for this item.",
                        item["id"],
                        now_iso,
                    ),
                )

    trace.append(
        f"[Verification Agent] Evaluated answers: passed={passed}, score={score}, attempts_remaining={attempts_remaining}. "
        + ("Routing to Recovery Coordinator." if passed else "Session locked without leaking secrets.")
    )

    return {
        "found_item_id": item["id"],
        "found_item": item,
        "lost_report_id": sess.get("lost_report_id"),
        "claimant_name": sess["claimant_name"],
        "claimant_email": sess["claimant_email"],
        "claimant_key": claimant_key,
        "verification_passed": passed,
        "verification_score": score,
        "verification_feedback": feedback,
        "attempts_remaining": attempts_remaining,
        "session_locked": not passed,
        "agent_trace": trace,
    }
