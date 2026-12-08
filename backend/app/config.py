"""Application configuration, security limits, and campus domain constants."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
# Private unredacted originals stored OUTSIDE any public static mount
PRIVATE_ORIGINALS_DIR = DATA_DIR / "private_originals"
PRIVATE_LOST_REFS_DIR = DATA_DIR / "private_lost_refs"
REDACTED_DIR = DATA_DIR / "redacted"
CHROMA_DIR = DATA_DIR / "chroma"
DB_PATH = DATA_DIR / "campus_lf.db"

for _d in (DATA_DIR, PRIVATE_ORIGINALS_DIR, PRIVATE_LOST_REFS_DIR, REDACTED_DIR, CHROMA_DIR):
    _d.mkdir(parents=True, exist_ok=True)

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

OPENCLIP_MODEL: str = os.getenv("OPENCLIP_MODEL", "ViT-B-32").strip()
OPENCLIP_PRETRAINED: str = os.getenv("OPENCLIP_PRETRAINED", "laion2b_s34b_b79k").strip()
ENABLE_OPENCLIP: bool = os.getenv("ENABLE_OPENCLIP", "true").strip().lower() in {"1", "true", "yes"}

MATCH_SIMILARITY_THRESHOLD: float = float(os.getenv("MATCH_SIMILARITY_THRESHOLD", "0.72"))
VERIFICATION_PASS_THRESHOLD: float = float(os.getenv("VERIFICATION_PASS_THRESHOLD", "0.80"))

# Explicit CORS allowlist (never '*')
_raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CORS_ORIGINS: list[str] = [o.strip() for o in _raw_origins.split(",") if o.strip() and o.strip() != "*"]
if not CORS_ORIGINS:
    CORS_ORIGINS = ["http://localhost:5173"]

# Security & anti-abuse limits
MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024  # 5 MB
MAX_VERIFY_ATTEMPTS_PER_ITEM: int = 2
MAX_ACTIVE_CLAIMS_PER_USER: int = 3
CLAIM_EXPIRY_HOURS: int = 48

# Reception staff authentication
RECEPTION_STAFF_PIN: str = os.getenv("RECEPTION_STAFF_PIN", "2468").strip()
RECEPTION_TOKEN_SECRET: str = os.getenv(
    "RECEPTION_TOKEN_SECRET",
    "campus-find-dev-reception-secret-change-me",
).strip()

VALID_CATEGORIES = [
    "ID Card",
    "Electronics",
    "Wallet",
    "Book",
    "Accessories",
    "Other",
]

HIGH_VALUE_CATEGORIES = {"ID Card", "Electronics", "Wallet"}

CUSTODY_STATUSES = {
    "REPORTED_BY_FINDER",
    "DEPOSITED_AT_RECEPTION",
    "OPEN",
    "VERIFIED_FOR_PICKUP",
    "HANDED_OVER",
    "DISPUTED",
}

CLAIMABLE_STATUSES = ("REPORTED_BY_FINDER", "DEPOSITED_AT_RECEPTION", "OPEN")

CAMPUS_LOCATIONS = [
    "Library",
    "Main Block",
    "Canteen",
    "Hostel",
    "Auditorium",
    "Sports Complex",
    "Science Lab",
    "Parking Lot",
]

CAMPUS_ADJACENCY: dict[str, set[str]] = {
    "Library": {"Main Block", "Science Lab", "Auditorium"},
    "Main Block": {"Library", "Auditorium", "Canteen", "Science Lab"},
    "Canteen": {"Main Block", "Hostel", "Sports Complex"},
    "Hostel": {"Canteen", "Sports Complex", "Parking Lot"},
    "Auditorium": {"Main Block", "Library", "Parking Lot"},
    "Sports Complex": {"Hostel", "Canteen", "Parking Lot"},
    "Science Lab": {"Library", "Main Block"},
    "Parking Lot": {"Auditorium", "Hostel", "Sports Complex"},
}


def location_proximity_score(loc_a: str, loc_b: str) -> float:
    """Return a [0.0, 1.0] campus proximity score between two locations."""
    a = (loc_a or "").strip()
    b = (loc_b or "").strip()
    if not a or not b:
        return 0.5
    if a.lower() == b.lower():
        return 1.0
    neighbors = CAMPUS_ADJACENCY.get(a, set())
    if any(n.lower() == b.lower() for n in neighbors):
        return 0.78
    for n in neighbors:
        if any(nn.lower() == b.lower() for nn in CAMPUS_ADJACENCY.get(n, set())):
            return 0.55
    return 0.30
