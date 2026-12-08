"""Shared LangGraph state schema for the 4-agent Campus Lost & Found pipeline."""

from __future__ import annotations

from typing import Any, Optional, TypedDict


class CampusLFState(TypedDict, total=False):
    mode: str

    # Intake Agent inputs / outputs
    raw_image_path: str
    redacted_image_path: str
    image_filename: str
    location_found: str
    found_timestamp: str
    finder_name: str
    finder_contact: str
    finder_notes: str
    extracted_metadata: dict[str, Any]
    found_item: dict[str, Any]
    reverse_matches: list[dict[str, Any]]

    # Matcher Agent inputs / outputs
    claimant_name: str
    claimant_email: str
    claimant_key: str
    client_ip: str
    description: str
    category: str
    location_lost: str
    lost_timestamp: str
    reference_image_path: Optional[str]
    lost_report_id: Optional[str]
    match_candidates: list[dict[str, Any]]

    # Verifier Agent (Human-in-the-loop) inputs / outputs
    found_item_id: str
    session_id: str
    langgraph_thread_id: str
    verification_questions: list[dict[str, str]]
    claimant_answers: list[dict[str, str]]
    verification_passed: bool
    verification_score: float
    verification_feedback: str
    attempts_remaining: int
    session_locked: bool

    # Recovery Coordinator Agent outputs
    claim_record: Optional[dict[str, Any]]

    # Audit trace across agents
    agent_trace: list[str]
