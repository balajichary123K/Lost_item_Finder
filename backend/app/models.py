"""Strict Pydantic v2 schemas with max_length, regex validation, and extra='forbid'."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field

ITEM_ID_PATTERN = r"^[a-zA-Z0-9_-]{4,64}$"
SESSION_ID_PATTERN = r"^ver_[a-f0-9]{6,32}$"
COLLECTION_CODE_PATTERN = r"^REC-[A-F0-9]{4}-[A-F0-9]{4}$"
ROLL_NO_PATTERN = r"^[A-Za-z0-9/_-]{3,32}$"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ExtractedMetadata(StrictModel):
    title: str = Field(..., min_length=1, max_length=120)
    category: str = Field(..., min_length=2, max_length=40)
    brand: str = Field(default="Unknown", max_length=60)
    primary_color: str = Field(default="Unknown", max_length=40)
    secondary_color: str = Field(default="None", max_length=40)
    visible_details: str = Field(..., min_length=1, max_length=600)
    hidden_verification_facts: list[str] = Field(default_factory=list, max_length=6)
    ocr_text: str = Field(default="", max_length=400)
    masked_ocr_text: str = Field(default="", max_length=400)
    extraction_source: str = Field(default="gemini-2.5-flash", max_length=80)


class FoundItemPublic(StrictModel):
    """Public redacted view (NEVER exposes hidden_verification_facts, raw OCR, finder info, or private original path)."""

    id: str
    title: str
    category: str
    brand: str
    primary_color: str
    secondary_color: str
    visible_details: str
    masked_ocr_text: str
    location_found: str
    found_timestamp: str
    redacted_image_url: str
    status: str
    shelf_bin: str = ""
    created_at: str


class FoundItemSubmissionResponse(StrictModel):
    item: FoundItemPublic
    extracted: ExtractedMetadata
    reverse_matches: list[dict[str, Any]] = Field(default_factory=list)
    agent_trace: list[str] = Field(default_factory=list)


class LostMatchCandidate(StrictModel):
    item: FoundItemPublic
    similarity_score: float
    vector_score: float
    attribute_score: float
    location_score: float
    temporal_compatible: bool
    match_reasons: list[str] = Field(default_factory=list)
    meets_threshold: bool


class LostMatchResponse(StrictModel):
    report_id: str
    threshold: float
    matches_found: int
    candidates: list[LostMatchCandidate]
    agent_trace: list[str] = Field(default_factory=list)


class VerifyStartRequest(StrictModel):
    found_item_id: str = Field(..., pattern=ITEM_ID_PATTERN)
    lost_report_id: Optional[str] = Field(default=None, pattern=ITEM_ID_PATTERN)
    claimant_name: str = Field(..., min_length=2, max_length=100)
    claimant_email: str = Field(default="", max_length=120)
    claimant_description: str = Field(default="", max_length=800)


class VerificationQuestion(StrictModel):
    id: str = Field(..., min_length=1, max_length=16)
    question: str = Field(..., min_length=5, max_length=400)


class VerifyStartResponse(StrictModel):
    session_id: str
    found_item_id: str
    item_title: str
    redacted_image_url: str
    questions: list[VerificationQuestion]
    attempts_remaining: int
    agent_trace: list[str] = Field(default_factory=list)


class VerifyAnswerItem(StrictModel):
    question_id: str = Field(..., min_length=1, max_length=16)
    answer: str = Field(..., min_length=1, max_length=500)


class VerifySubmitRequest(StrictModel):
    session_id: str = Field(..., pattern=SESSION_ID_PATTERN)
    answers: list[VerifyAnswerItem] = Field(..., min_length=1, max_length=5)


class ClaimRecordPublic(StrictModel):
    id: str
    collection_code: str
    qr_data_uri: str
    found_item_id: str
    item_title: str
    item_category: str
    location_found: str
    shelf_bin: str = ""
    redacted_image_url: str
    claimant_name: str
    claimant_email: str
    status: str
    pickup_instructions: str
    verified_at: str
    expires_at: str = ""
    handed_over_at: Optional[str] = None
    handed_over_by: Optional[str] = None
    student_roll_no: str = ""


class VerifySubmitResponse(StrictModel):
    session_id: str
    passed: bool
    locked: bool = False
    attempts_remaining: int = 0
    score: float
    feedback: str
    claim: Optional[ClaimRecordPublic] = None
    agent_trace: list[str] = Field(default_factory=list)


class ReceptionAuthRequest(StrictModel):
    staff_id: str = Field(..., min_length=2, max_length=60)
    pin: str = Field(..., min_length=4, max_length=32)


class ReceptionAuthResponse(StrictModel):
    token: str
    staff_id: str
    expires_in_seconds: int


class ReceptionDepositRequest(StrictModel):
    item_id: str = Field(..., pattern=ITEM_ID_PATTERN)
    shelf_bin: str = Field(..., min_length=1, max_length=32)
    notes: str = Field(default="", max_length=300)


class ReceptionLookupResponse(StrictModel):
    collection_code: str
    status: str
    claimant_name: str
    claimant_email: str
    verified_at: str
    expires_at: str
    handed_over_at: Optional[str] = None
    handed_over_by: Optional[str] = None
    student_roll_no: str = ""
    pickup_instructions: str
    reception_notes: str
    dispute_reason: str = ""
    item_id: str
    item_title: str
    item_status: str
    shelf_bin: str
    category: str
    brand: str
    primary_color: str
    secondary_color: str
    visible_details: str
    hidden_verification_facts: list[str]
    ocr_text: str
    location_found: str
    found_timestamp: str
    private_image_endpoint: str
    redacted_image_url: str
    qr_data_uri: str
    qa_transcript: list[dict[str, str]] = Field(default_factory=list)


class ReceptionRedeemRequest(StrictModel):
    collection_code: str = Field(..., pattern=COLLECTION_CODE_PATTERN)
    student_roll_no: str = Field(..., pattern=ROLL_NO_PATTERN)
    id_verified: bool = Field(...)
    notes: str = Field(default="", max_length=400)


class ReceptionRedeemResponse(StrictModel):
    success: bool
    collection_code: str
    status: str
    student_roll_no: str
    handed_over_at: str
    handed_over_by: str
    message: str


class ReceptionDisputeRequest(StrictModel):
    item_id: str = Field(..., pattern=ITEM_ID_PATTERN)
    collection_code: Optional[str] = Field(default=None, pattern=COLLECTION_CODE_PATTERN)
    reason: str = Field(..., min_length=5, max_length=500)


class StatsResponse(StrictModel):
    total_found: int
    available_count: int
    deposited_at_reception: int
    matched_or_verified: int
    returned_at_reception: int
    disputed_count: int
    open_lost_reports: int
    vector_backend: str
    vision_mode: str
    embedding_mode: str
