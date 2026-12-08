"""Rate-limited Ownership Verification endpoints with attempt caps and claim limits."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from app.agents.graph import run_verify_start_workflow, run_verify_submit_workflow
from app.config import (
    CLAIMABLE_STATUSES,
    MAX_ACTIVE_CLAIMS_PER_USER,
    MAX_VERIFY_ATTEMPTS_PER_ITEM,
)
from app.db import db_session, expire_stale_claims
from app.models import (
    ClaimRecordPublic,
    VerificationQuestion,
    VerifyStartRequest,
    VerifyStartResponse,
    VerifySubmitRequest,
    VerifySubmitResponse,
)
from app.services.security import normalize_claimant_key, rate_limit_verify

router = APIRouter(prefix="/api/verify", tags=["verification"])


@router.post(
    "/start",
    response_model=VerifyStartResponse,
    dependencies=[Depends(rate_limit_verify.dependency())],
)
def start_verification(req: VerifyStartRequest, request: Request):
    """Launch Verification Agent after enforcing claimability, max 2 attempts/item, and max 3 active claims/user."""
    expire_stale_claims()

    claimant_key = normalize_claimant_key(req.claimant_name, req.claimant_email)
    client_ip = request.client.host if request.client else "unknown"

    with db_session() as conn:
        row = conn.execute("SELECT * FROM found_items WHERE id = ?", (req.found_item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Found item not found.")
        item = dict(row)

        if item["status"] not in CLAIMABLE_STATUSES:
            raise HTTPException(
                status_code=409,
                detail=f"This item is currently locked ({item['status'].replace('_', ' ').lower()}).",
            )

        active_claims = conn.execute(
            "SELECT COUNT(*) FROM claims WHERE claimant_key = ? AND status = 'VERIFIED_FOR_PICKUP'",
            (claimant_key,),
        ).fetchone()[0]
        if active_claims >= MAX_ACTIVE_CLAIMS_PER_USER:
            raise HTTPException(
                status_code=429,
                detail=f"Maximum {MAX_ACTIVE_CLAIMS_PER_USER} active claims allowed per user. Collect or resolve existing passes first.",
            )

        failed_attempts = conn.execute(
            """
            SELECT COUNT(*) FROM verification_sessions
            WHERE found_item_id = ? AND (claimant_key = ? OR (client_ip != 'unknown' AND client_ip = ?))
              AND status IN ('FAILED', 'LOCKED')
            """,
            (req.found_item_id, claimant_key, client_ip),
        ).fetchone()[0]

        if failed_attempts >= MAX_VERIFY_ATTEMPTS_PER_ITEM:
            raise HTTPException(
                status_code=403,
                detail="Verification attempts exhausted for this item. Your access to verify this item is locked.",
            )

    result = run_verify_start_workflow(
        {
            "found_item_id": req.found_item_id,
            "lost_report_id": req.lost_report_id,
            "claimant_name": req.claimant_name,
            "claimant_email": req.claimant_email,
            "claimant_key": claimant_key,
            "client_ip": client_ip,
            "description": req.claimant_description,
        }
    )

    questions = [
        VerificationQuestion(id=q["id"], question=q["question"])
        for q in result["verification_questions"]
    ]
    return VerifyStartResponse(
        session_id=result["session_id"],
        found_item_id=req.found_item_id,
        item_title=item["title"],
        redacted_image_url=item["redacted_image_path"],
        questions=questions,
        attempts_remaining=result.get("attempts_remaining", MAX_VERIFY_ATTEMPTS_PER_ITEM),
        agent_trace=result.get("agent_trace") or [],
    )


@router.post(
    "/submit",
    response_model=VerifySubmitResponse,
    dependencies=[Depends(rate_limit_verify.dependency())],
)
def submit_verification(req: VerifySubmitRequest, request: Request):
    """Resume LangGraph Verification -> Recovery Coordinator with claimant answers."""
    expire_stale_claims()

    with db_session() as conn:
        sess_row = conn.execute(
            "SELECT * FROM verification_sessions WHERE id = ?", (req.session_id,)
        ).fetchone()
        if not sess_row:
            raise HTTPException(status_code=404, detail="Verification session not found.")
        sess = dict(sess_row)

        if sess.get("locked") or sess["status"] in ("FAILED", "LOCKED"):
            raise HTTPException(
                status_code=403,
                detail="This verification session is locked after a failed attempt.",
            )
        if sess["status"] == "PASSED":
            raise HTTPException(status_code=409, detail="This verification session already passed.")

        item_row = conn.execute(
            "SELECT status FROM found_items WHERE id = ?", (sess["found_item_id"],)
        ).fetchone()
        if not item_row or item_row["status"] not in CLAIMABLE_STATUSES:
            raise HTTPException(
                status_code=409,
                detail="This item has already been claimed or is unavailable.",
            )

        claimant_key = sess.get("claimant_key") or normalize_claimant_key(
            sess["claimant_name"], sess["claimant_email"]
        )
        active_claims = conn.execute(
            "SELECT COUNT(*) FROM claims WHERE claimant_key = ? AND status = 'VERIFIED_FOR_PICKUP'",
            (claimant_key,),
        ).fetchone()[0]
        if active_claims >= MAX_ACTIVE_CLAIMS_PER_USER:
            raise HTTPException(
                status_code=429,
                detail=f"Maximum {MAX_ACTIVE_CLAIMS_PER_USER} active claims allowed per user.",
            )

    answers_payload = [{"question_id": a.question_id, "answer": a.answer} for a in req.answers]
    result = run_verify_submit_workflow(
        session_id=req.session_id,
        thread_id=sess["langgraph_thread_id"],
        answers=answers_payload,
    )

    claim_data = result.get("claim_record")
    claim_model = ClaimRecordPublic(**claim_data) if claim_data else None

    return VerifySubmitResponse(
        session_id=req.session_id,
        passed=bool(result.get("verification_passed")),
        locked=bool(result.get("session_locked", False)),
        attempts_remaining=int(result.get("attempts_remaining", 0)),
        score=float(result.get("verification_score", 0.0)),
        feedback=str(result.get("verification_feedback", "")),
        claim=claim_model,
        agent_trace=result.get("agent_trace") or [],
    )
