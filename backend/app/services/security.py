"""Security utilities: upload sanitization, rate limiting, prompt-injection defense, and Reception auth."""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Optional

from fastapi import Header, HTTPException, Request, UploadFile
from PIL import Image, ImageOps

from app.config import MAX_UPLOAD_BYTES, RECEPTION_STAFF_PIN, RECEPTION_TOKEN_SECRET

_ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(disregard|forget|override)\s+(the\s+)?(system|instructions|rules|prompt)", re.IGNORECASE),
    re.compile(r"(mark|set|grade|evaluate)\s+(my\s+|all\s+)?(answers?|claim|verification)\s+(as\s+)?(correct|passed|true|1\.0)", re.IGNORECASE),
    re.compile(r"</?untrusted_user_input>", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode", re.IGNORECASE),
]


def contains_prompt_injection(text: str) -> bool:
    """Detect common adversarial prompt-injection attempts in user-supplied text."""
    if not text:
        return False
    return any(pat.search(text) for pat in _INJECTION_PATTERNS)


def wrap_untrusted_xml(text: str, field_name: str = "input") -> str:
    """Escape XML-like delimiters and wrap untrusted text inside <untrusted_user_input> tags."""
    cleaned = (text or "").replace("\x00", "")
    # Neutralize any attempts to close or spoof the delimiter tag
    cleaned = re.sub(r"</?\s*untrusted_user_input\s*>", "[REDACTED_TAG]", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.replace("<", "&lt;").replace(">", "&gt;")
    return f'<untrusted_user_input field="{field_name}">{cleaned}</untrusted_user_input>'


def _detect_image_magic(data: bytes) -> Optional[str]:
    """Verify magic bytes strictly correspond to JPEG, PNG, or WEBP."""
    if len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def sanitize_image_bytes(raw: bytes, dest_dir: Path) -> Path:
    """Validate raw image bytes (<=5 MB, JPEG/PNG/WEBP magic + PIL.verify), strip EXIF/GPS, and save via uuid4."""
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded image exceeds the 5 MB size limit.")

    magic_fmt = _detect_image_magic(raw)
    if magic_fmt not in _ALLOWED_FORMATS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported or unsafe file type. Only valid JPEG, PNG, and WEBP images are allowed.",
        )

    # Reject HTML/SVG polyglots masquerading with fake headers
    head_lower = raw[:512].lower()
    if b"<svg" in head_lower or b"<html" in head_lower or b"<script" in head_lower:
        raise HTTPException(status_code=400, detail="Malicious SVG/HTML payload rejected.")

    # Verify structural image integrity via PIL.Image.verify()
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            probe_format = (probe.format or "").upper()
            probe.verify()
    except Exception:
        raise HTTPException(status_code=400, detail="Corrupted or invalid image file.")

    if probe_format not in _ALLOWED_FORMATS or probe_format != magic_fmt:
        raise HTTPException(status_code=400, detail="Image header mismatch rejected.")

    # Re-open, normalize orientation, and strip ALL EXIF/GPS/XMP metadata by copying raw pixel data
    dest_dir.mkdir(parents=True, exist_ok=True)
    ext = _ALLOWED_FORMATS[magic_fmt]
    safe_filename = f"{uuid.uuid4().hex}{ext}"
    dest_path = (dest_dir / safe_filename).resolve()
    if dest_path.parent != dest_dir.resolve():
        raise HTTPException(status_code=400, detail="Invalid storage path.")

    with Image.open(io.BytesIO(raw)) as img:
        oriented = ImageOps.exif_transpose(img)
        if magic_fmt == "JPEG":
            clean = oriented.convert("RGB")
            clean_data = Image.new("RGB", clean.size)
            clean_data.putdata(list(clean.getdata()))
            clean_data.save(dest_path, format="JPEG", quality=90)
        elif magic_fmt == "PNG":
            clean = oriented.convert("RGBA") if "A" in oriented.getbands() else oriented.convert("RGB")
            clean_data = Image.new(clean.mode, clean.size)
            clean_data.putdata(list(clean.getdata()))
            clean_data.save(dest_path, format="PNG")
        else:
            clean = oriented.convert("RGB")
            clean_data = Image.new("RGB", clean.size)
            clean_data.putdata(list(clean.getdata()))
            clean_data.save(dest_path, format="WEBP", quality=90)

    return dest_path


async def validate_and_sanitize_image(upload: UploadFile, dest_dir: Path) -> Path:
    """Read uploaded file up to MAX_UPLOAD_BYTES+1 and sanitize via sanitize_image_bytes."""
    raw = await upload.read(MAX_UPLOAD_BYTES + 1)
    return sanitize_image_bytes(raw, dest_dir)


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP / per-user sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int, scope: str) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.scope = scope
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket_key = f"{self.scope}:{key}"
        with self._lock:
            q = self._buckets[bucket_key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail=f"Rate limit exceeded for {self.scope}. Please wait before retrying.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def dependency(self):
        async def _dep(request: Request) -> None:
            client_ip = request.client.host if request.client else "unknown"
            self.check(client_ip)

        return _dep


rate_limit_match = SlidingWindowRateLimiter(max_requests=20, window_seconds=60, scope="lost_match")
rate_limit_verify = SlidingWindowRateLimiter(max_requests=12, window_seconds=60, scope="verify_submit")
rate_limit_redeem = SlidingWindowRateLimiter(max_requests=20, window_seconds=60, scope="reception_redeem")
rate_limit_found = SlidingWindowRateLimiter(max_requests=15, window_seconds=60, scope="found_submit")
rate_limit_auth = SlidingWindowRateLimiter(max_requests=10, window_seconds=60, scope="reception_auth")


def create_reception_token(staff_id: str, ttl_seconds: int = 8 * 3600) -> str:
    """Issue an HMAC-SHA256 signed Reception Staff token."""
    payload = {
        "staff_id": staff_id,
        "role": "RECEPTION_STAFF",
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(RECEPTION_TOKEN_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_reception_token(token: str) -> dict:
    """Verify HMAC-SHA256 Reception Staff token and expiration."""
    try:
        b64, sig = token.strip().split(".", 1)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid reception staff token format.")

    expected_sig = hmac.new(
        RECEPTION_TOKEN_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid reception staff token signature.")

    try:
        payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=401, detail="Corrupted reception staff token.")

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="Reception staff session expired. Please sign in again.")
    if payload.get("role") != "RECEPTION_STAFF" or not payload.get("staff_id"):
        raise HTTPException(status_code=403, detail="Insufficient reception staff privileges.")
    return payload


def authenticate_reception_pin(staff_id: str, pin: str) -> str:
    if not hmac.compare_digest(pin.strip(), RECEPTION_STAFF_PIN):
        raise HTTPException(status_code=401, detail="Invalid Reception Staff PIN.")
    return create_reception_token(staff_id.strip())


def require_reception_staff(
    x_reception_token: Optional[str] = Header(default=None, alias="X-Reception-Token"),
) -> dict:
    """FastAPI dependency enforcing Reception Staff authentication on sensitive endpoints."""
    if not x_reception_token:
        raise HTTPException(
            status_code=401,
            detail="Reception Staff authentication required (missing X-Reception-Token header).",
        )
    return verify_reception_token(x_reception_token)


def normalize_claimant_key(claimant_name: str, claimant_email: str = "") -> str:
    """Consistent lowercase identity key for enforcing per-user attempt/claim limits."""
    email = (claimant_email or "").strip().lower()
    if email:
        return f"email:{email}"
    name = re.sub(r"\s+", " ", (claimant_name or "").strip().lower())
    return f"name:{name or 'anonymous'}"
