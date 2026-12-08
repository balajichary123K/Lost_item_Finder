"""Database initialization and realistic 10-item campus seed script (custody + audit logs)."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

from app.config import CLAIM_EXPIRY_HOURS, PRIVATE_ORIGINALS_DIR, REDACTED_DIR
from app.db import db_session, init_db, record_audit_log, vector_store
from app.services.embeddings import embedder
from app.services.image_utils import (
    create_redacted_preview,
    generate_campus_item_photo,
    mask_ocr_text,
)
from app.services.qr_utils import generate_qr_data_uri
from app.services.security import normalize_claimant_key

logger = logging.getLogger(__name__)


def _demo_items(now: datetime) -> list[dict]:
    return [
        {
            "id": "found_demo_01",
            "title": "Blue Campus Student ID Card",
            "category": "ID Card",
            "brand": "Campus University",
            "primary_color": "Blue",
            "secondary_color": "White",
            "visible_details": "Standard university student identification card on a thin blue clip. Photo and personal digits are redacted.",
            "hidden_verification_facts": [
                "Student ID number ends with 4829",
                "Small cracked laminate corner on the top-left",
                "Department printed on card is Computer Science",
            ],
            "ocr_text": "UNIV-CS-2026-4829 AARAV SHARMA",
            "location_found": "Library",
            "found_timestamp": (now - timedelta(hours=3)).isoformat(),
            "status": "DEPOSITED_AT_RECEPTION",
            "shelf_bin": "Shelf A-01",
            "photo_spec": {
                "bg_color": (226, 232, 240),
                "item_color": (248, 250, 252),
                "accent_color": (30, 64, 175),
                "shape": "card",
                "title_label": "CAMPUS UNIVERSITY ID",
                "detail_lines": ["AARAV SHARMA", "ID: 2026-4829", "DEPT: CSE", "VALID: 2028"],
                "badge_text": "",
            },
        },
        {
            "id": "found_demo_02",
            "title": "Matte Black Wireless Earbuds Case",
            "category": "Electronics",
            "brand": "Sony",
            "primary_color": "Black",
            "secondary_color": "Grey",
            "visible_details": "Compact oval matte black wireless earbuds charging case found near the Canteen seating tables.",
            "hidden_verification_facts": [
                "Holographic astronaut sticker on the back of the case",
                "Tiny scratch beside the USB-C charging port",
            ],
            "ocr_text": "SONY WF-C700N",
            "location_found": "Canteen",
            "found_timestamp": (now - timedelta(hours=5)).isoformat(),
            "status": "DEPOSITED_AT_RECEPTION",
            "shelf_bin": "Shelf B-03",
            "photo_spec": {
                "bg_color": (214, 211, 209),
                "item_color": (30, 32, 38),
                "accent_color": (71, 85, 105),
                "shape": "earbuds",
                "title_label": "SONY",
                "detail_lines": ["SONY", "WF-C700N", "5V USB-C"],
                "badge_text": "ASTRO STICKER",
            },
        },
        {
            "id": "found_demo_03",
            "title": "Silver Anker 20000mAh Power Bank",
            "category": "Electronics",
            "brand": "Anker",
            "primary_color": "Silver",
            "secondary_color": "Black",
            "visible_details": "Metallic silver portable USB-C power bank left on a lecture hall desk in Main Block.",
            "hidden_verification_facts": [
                "Strip of blue masking tape on the bottom edge",
                "Initials R.K. written in black marker near the USB port",
            ],
            "ocr_text": "ANKER PowerCore 20000mAh SN-AK9921",
            "location_found": "Main Block",
            "found_timestamp": (now - timedelta(hours=8)).isoformat(),
            "status": "DEPOSITED_AT_RECEPTION",
            "shelf_bin": "Shelf B-05",
            "photo_spec": {
                "bg_color": (229, 231, 235),
                "item_color": (148, 163, 184),
                "accent_color": (15, 23, 42),
                "shape": "powerbank",
                "title_label": "ANKER 20K",
                "detail_lines": ["PowerCore 20000mAh", "USB-C PD 30W", "R.K. MARK"],
                "badge_text": "BLUE TAPE",
            },
        },
        {
            "id": "found_demo_04",
            "title": "Spiral CS-301 Course Notebook",
            "category": "Book",
            "brand": "Classmate",
            "primary_color": "Navy",
            "secondary_color": "White",
            "visible_details": "Navy blue hardcover spiral notebook recovered from the Auditorium front rows.",
            "hidden_verification_facts": [
                "Yellow sticky note bookmark sticking out near page 42",
                "Handwritten Tuesday lab schedule inside the front cover",
            ],
            "ocr_text": "CS-301 DATA STRUCTURES & ALGORITHMS",
            "location_found": "Auditorium",
            "found_timestamp": (now - timedelta(hours=12)).isoformat(),
            "status": "DEPOSITED_AT_RECEPTION",
            "shelf_bin": "Shelf C-02",
            "photo_spec": {
                "bg_color": (241, 245, 249),
                "item_color": (30, 58, 138),
                "accent_color": (15, 23, 42),
                "shape": "book",
                "title_label": "CS-301 NOTES",
                "detail_lines": ["Algorithms", "Semester V", "Page 42 Tab"],
                "badge_text": "STICKY TAB",
            },
        },
        {
            "id": "found_demo_05",
            "title": "Brown Leather Bi-fold Wallet",
            "category": "Wallet",
            "brand": "Fossil",
            "primary_color": "Brown",
            "secondary_color": "Black",
            "visible_details": "Classic stitched brown leather wallet found near the Hostel common room lounge.",
            "hidden_verification_facts": [
                "Contains a folded library checkout receipt and a metro transit card",
                "Small torn stitching on the inner coin pocket",
            ],
            "ocr_text": "FOSSIL GENUINE LEATHER",
            "location_found": "Hostel",
            "found_timestamp": (now - timedelta(hours=16)).isoformat(),
            "status": "DEPOSITED_AT_RECEPTION",
            "shelf_bin": "Vault V-02",
            "photo_spec": {
                "bg_color": (231, 229, 228),
                "item_color": (120, 66, 36),
                "accent_color": (69, 39, 19),
                "shape": "wallet",
                "title_label": "FOSSIL",
                "detail_lines": ["METRO PASS", "FOSSIL", "GENUINE LEATHER", "INNER RECEIPT"],
                "badge_text": "",
            },
        },
        {
            "id": "found_demo_06",
            "title": "Teal Insulated Water Bottle",
            "category": "Accessories",
            "brand": "Hydro Flask",
            "primary_color": "Teal",
            "secondary_color": "Black",
            "visible_details": "Stainless steel teal insulated flask with black screw cap left by the Sports Complex bleachers.",
            "hidden_verification_facts": [
                "Mountain peak sticker near the bottom base",
                "Small circular dent on the lower rim",
            ],
            "ocr_text": "HYDRO FLASK 32 OZ",
            "location_found": "Sports Complex",
            "found_timestamp": (now - timedelta(hours=20)).isoformat(),
            "status": "DEPOSITED_AT_RECEPTION",
            "shelf_bin": "Rack D-08",
            "photo_spec": {
                "bg_color": (224, 242, 254),
                "item_color": (13, 148, 136),
                "accent_color": (17, 94, 89),
                "shape": "bottle",
                "title_label": "HYDRO FLASK",
                "detail_lines": ["32 OZ", "INSULATED", "STEEL"],
                "badge_text": "MTN STICKER",
            },
        },
        {
            "id": "found_demo_07",
            "title": "Grey Casio Scientific Calculator",
            "category": "Electronics",
            "brand": "Casio",
            "primary_color": "Grey",
            "secondary_color": "Black",
            "visible_details": "Non-programmable scientific calculator with slide-on protective case left on Science Lab bench 4.",
            "hidden_verification_facts": [
                "Name Priya Nair lightly etched on the back of the slide-on cover",
                "Battery compartment lid secured with a small strip of clear tape",
            ],
            "ocr_text": "CASIO fx-991EX CLASSWIZ",
            "location_found": "Science Lab",
            "found_timestamp": (now - timedelta(days=1, hours=2)).isoformat(),
            "status": "DEPOSITED_AT_RECEPTION",
            "shelf_bin": "Shelf B-09",
            "photo_spec": {
                "bg_color": (226, 232, 240),
                "item_color": (71, 85, 105),
                "accent_color": (15, 23, 42),
                "shape": "other",
                "title_label": "CASIO fx-991EX",
                "detail_lines": ["CLASSWIZ", "NATURAL-V.P.A.M.", "PRIYA NAIR"],
                "badge_text": "CLEAR TAPE",
            },
        },
        {
            "id": "found_demo_08",
            "title": "White Library Smart Access Card",
            "category": "ID Card",
            "brand": "Campus Library",
            "primary_color": "White",
            "secondary_color": "Teal",
            "visible_details": "RFID library access smart card found beside the second-floor study carrels.",
            "hidden_verification_facts": [
                "Card serial ends with 9104",
                "Green star hole-punch mark near the lanyard slot",
            ],
            "ocr_text": "LIB-RFID-9104 ROHAN VERMA",
            "location_found": "Library",
            "found_timestamp": (now - timedelta(days=1, hours=5)).isoformat(),
            "status": "VERIFIED_FOR_PICKUP",
            "shelf_bin": "Shelf A-04",
            "photo_spec": {
                "bg_color": (236, 253, 245),
                "item_color": (255, 255, 255),
                "accent_color": (13, 148, 136),
                "shape": "card",
                "title_label": "LIBRARY SMART PASS",
                "detail_lines": ["ROHAN VERMA", "LIB-9104", "24/7 ACCESS", "GREEN STAR"],
                "badge_text": "",
            },
        },
        {
            "id": "found_demo_09",
            "title": "Charcoal Eyeglasses Hard Case",
            "category": "Accessories",
            "brand": "Ray-Ban",
            "primary_color": "Grey",
            "secondary_color": "Orange",
            "visible_details": "Pebbled charcoal snap-shut glasses case found on a study table near Main Block atrium.",
            "hidden_verification_facts": [
                "Bright orange microfiber cloth inside with a cafe logo",
                "Folded optical prescription slip tucked under the inner lining",
            ],
            "ocr_text": "RAY-BAN EYEWEAR",
            "location_found": "Main Block",
            "found_timestamp": (now - timedelta(days=1, hours=9)).isoformat(),
            "status": "REPORTED_BY_FINDER",
            "shelf_bin": "",
            "photo_spec": {
                "bg_color": (244, 244, 245),
                "item_color": (51, 65, 85),
                "accent_color": (234, 88, 12),
                "shape": "other",
                "title_label": "RAY-BAN CASE",
                "detail_lines": ["CHARCOAL SHELL", "ORANGE CLOTH", "RX SLIP INSIDE"],
                "badge_text": "",
            },
        },
        {
            "id": "found_demo_10",
            "title": "Red USB-C Flash Drive on Lanyard",
            "category": "Other",
            "brand": "SanDisk",
            "primary_color": "Red",
            "secondary_color": "Yellow",
            "visible_details": "Compact red USB flash drive attached to a woven campus lanyard recovered from Science Lab.",
            "hidden_verification_facts": [
                "Attached to a yellow robotics club keychain charm",
                "White paper tag reads THESIS_FINAL",
            ],
            "ocr_text": "SANDISK 128GB THESIS_FINAL",
            "location_found": "Science Lab",
            "found_timestamp": (now - timedelta(days=2)).isoformat(),
            "status": "HANDED_OVER",
            "shelf_bin": "Shelf B-11",
            "photo_spec": {
                "bg_color": (254, 242, 242),
                "item_color": (185, 28, 28),
                "accent_color": (234, 179, 8),
                "shape": "other",
                "title_label": "SANDISK 128GB",
                "detail_lines": ["USB-C DRIVE", "THESIS_FINAL", "ROBOTICS CHARM"],
                "badge_text": "YELLOW CHARM",
            },
        },
    ]


def seed_database(force: bool = False) -> None:
    """Initialize SQLite + ChromaDB and populate 10 realistic demo items if empty."""
    init_db()

    with db_session() as conn:
        count = conn.execute("SELECT COUNT(*) FROM found_items").fetchone()[0]
        if count > 0 and not force:
            for row in conn.execute(
                "SELECT id, category, location_found, brand, primary_color, embedding_json FROM found_items"
            ).fetchall():
                vector_store.upsert_item(
                    item_id=row["id"],
                    embedding=json.loads(row["embedding_json"]),
                    metadata={
                        "category": row["category"],
                        "location_found": row["location_found"],
                        "brand": row["brand"],
                        "primary_color": row["primary_color"],
                    },
                )
            return

        if force:
            conn.executescript(
                "DELETE FROM audit_logs; DELETE FROM notifications; DELETE FROM claims; DELETE FROM verification_sessions; DELETE FROM lost_reports; DELETE FROM found_items;"
            )

    now = datetime.now(timezone.utc)
    items = _demo_items(now)

    for item in items:
        raw_filename = f"{item['id']}.jpg"
        redacted_filename = f"redacted_{item['id']}.jpg"
        raw_path = PRIVATE_ORIGINALS_DIR / raw_filename
        redacted_path = REDACTED_DIR / redacted_filename

        generate_campus_item_photo(raw_path, **item["photo_spec"])
        create_redacted_preview(raw_path, redacted_path)

        hint_text = (
            f"{item['title']} {item['category']} {item['brand']} "
            f"{item['primary_color']} {item['visible_details']}"
        )
        embedding = embedder.embed_image(raw_path, hint_text=hint_text)
        masked_ocr = mask_ocr_text(item["ocr_text"])
        is_deposited = item["status"] != "REPORTED_BY_FINDER"

        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO found_items (
                    id, title, category, brand, primary_color, secondary_color,
                    visible_details, hidden_verification_facts, ocr_text, masked_ocr_text,
                    location_found, found_timestamp, finder_name, finder_contact,
                    image_path, redacted_image_path, embedding_json, status,
                    shelf_bin, deposited_at, deposited_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["title"],
                    item["category"],
                    item["brand"],
                    item["primary_color"],
                    item["secondary_color"],
                    item["visible_details"],
                    json.dumps(item["hidden_verification_facts"]),
                    item["ocr_text"],
                    masked_ocr,
                    item["location_found"],
                    item["found_timestamp"],
                    "Campus Security Volunteer",
                    "desk@campus.edu",
                    raw_filename,
                    f"/redacted/{redacted_filename}",
                    json.dumps(embedding),
                    item["status"],
                    item["shelf_bin"],
                    item["found_timestamp"] if is_deposited else None,
                    "Desk-Staff-01" if is_deposited else None,
                    item["found_timestamp"],
                ),
            )

        vector_store.upsert_item(
            item_id=item["id"],
            embedding=embedding,
            metadata={
                "category": item["category"],
                "location_found": item["location_found"],
                "brand": item["brand"],
                "primary_color": item["primary_color"],
            },
        )

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO verification_sessions (
                id, found_item_id, lost_report_id, claimant_name, claimant_email,
                claimant_key, client_ip, questions_json, answers_json, evaluation_json,
                passed, locked, attempts, langgraph_thread_id, status, created_at
            ) VALUES (?, 'found_demo_08', NULL, 'Rohan Verma', 'rohan.verma@campus.edu', ?, '127.0.0.1', ?, ?, ?, 1, 0, 1, 'ver_demo_08', 'PASSED', ?)
            """,
            (
                "ver_demo_08",
                normalize_claimant_key("Rohan Verma", "rohan.verma@campus.edu"),
                json.dumps([{"id": "q1", "question": "What are the last 4 digits of the card serial?", "fact_ref": "9104"}]),
                json.dumps([{"question_id": "q1", "answer": "9104"}]),
                json.dumps({"passed": True, "score": 1.0, "feedback": "Verified"}),
                (now - timedelta(hours=6)).isoformat(),
            ),
        )
        conn.execute(
            """
            INSERT INTO verification_sessions (
                id, found_item_id, lost_report_id, claimant_name, claimant_email,
                claimant_key, client_ip, questions_json, answers_json, evaluation_json,
                passed, locked, attempts, langgraph_thread_id, status, created_at
            ) VALUES (?, 'found_demo_10', NULL, 'Meera Patel', 'meera.patel@campus.edu', ?, '127.0.0.1', ?, ?, ?, 1, 0, 1, 'ver_demo_10', 'PASSED', ?)
            """,
            (
                "ver_demo_10",
                normalize_claimant_key("Meera Patel", "meera.patel@campus.edu"),
                json.dumps([{"id": "q1", "question": "Describe any attached keychain charm on the drive.", "fact_ref": "yellow robotics club keychain charm"}]),
                json.dumps([{"question_id": "q1", "answer": "Yellow robotics club charm"}]),
                json.dumps({"passed": True, "score": 0.95, "feedback": "Verified"}),
                (now - timedelta(days=1)).isoformat(),
            ),
        )

        code_08 = "REC-74A9-2F1C"
        verified_08 = now - timedelta(hours=6)
        expires_08 = verified_08 + timedelta(hours=CLAIM_EXPIRY_HOURS)
        qr_08 = generate_qr_data_uri(
            {
                "collection_code": code_08,
                "item_id": "found_demo_08",
                "claim_id": "clm_demo_08",
                "claimant": "Rohan Verma",
                "expires_at": expires_08.isoformat(),
                "desk": "College Reception",
            }
        )
        conn.execute(
            """
            INSERT INTO claims (
                id, collection_code, qr_data_uri, found_item_id, lost_report_id,
                verification_session_id, claimant_name, claimant_email, claimant_key,
                student_roll_no, status, pickup_instructions, reception_notes, dispute_reason,
                verified_at, expires_at
            ) VALUES (?, ?, ?, 'found_demo_08', NULL, 'ver_demo_08', 'Rohan Verma', 'rohan.verma@campus.edu', ?, '', 'VERIFIED_FOR_PICKUP', ?, '', '', ?, ?)
            """,
            (
                "clm_demo_08",
                code_08,
                qr_08,
                normalize_claimant_key("Rohan Verma", "rohan.verma@campus.edu"),
                f"Present Collection Code {code_08} and your College Roll Number at College Reception (Shelf A-04) within 48 hours.",
                verified_08.isoformat(),
                expires_08.isoformat(),
            ),
        )

        code_10 = "REC-39B4-8E2D"
        verified_10 = now - timedelta(days=1)
        expires_10 = verified_10 + timedelta(hours=CLAIM_EXPIRY_HOURS)
        qr_10 = generate_qr_data_uri(
            {
                "collection_code": code_10,
                "item_id": "found_demo_10",
                "claim_id": "clm_demo_10",
                "claimant": "Meera Patel",
                "desk": "College Reception",
            }
        )
        conn.execute(
            """
            INSERT INTO claims (
                id, collection_code, qr_data_uri, found_item_id, lost_report_id,
                verification_session_id, claimant_name, claimant_email, claimant_key,
                student_roll_no, status, pickup_instructions, reception_notes, dispute_reason,
                verified_at, expires_at, handed_over_at, handed_over_by
            ) VALUES (?, ?, ?, 'found_demo_10', NULL, 'ver_demo_10', 'Meera Patel', 'meera.patel@campus.edu', ?, '2024CS042', 'HANDED_OVER', ?, 'Checked student ID and robotics charm.', '', ?, ?, ?, 'Desk-Staff-01')
            """,
            (
                "clm_demo_10",
                code_10,
                qr_10,
                normalize_claimant_key("Meera Patel", "meera.patel@campus.edu"),
                f"Present Collection Code {code_10} at College Reception.",
                verified_10.isoformat(),
                expires_10.isoformat(),
                (now - timedelta(hours=18)).isoformat(),
            ),
        )

        record_audit_log(
            conn,
            event_type="ITEM_HANDED_OVER",
            item_id="found_demo_10",
            claim_id="clm_demo_10",
            collection_code=code_10,
            student_roll_no="2024CS042",
            reception_staff_id="Desk-Staff-01",
            shelf_bin="Shelf B-11",
            details={"notes": "Initial seeded handover", "id_verified": True},
        )

        open_desc = "Green compact folding umbrella with wooden handle lost near Library"
        open_vec = embedder.embed_text(f"Accessories {open_desc}")
        conn.execute(
            """
            INSERT INTO lost_reports (
                id, claimant_name, claimant_email, description, category,
                location_lost, lost_timestamp, reference_image_path, embedding_json, status, created_at
            ) VALUES (?, 'Ananya Rao', 'ananya.rao@campus.edu', ?, 'Accessories', 'Library', ?, NULL, ?, 'OPEN', ?)
            """,
            (
                "lost_demo_open_01",
                open_desc,
                (now - timedelta(hours=4)).isoformat(),
                json.dumps(open_vec),
                (now - timedelta(hours=4)).isoformat(),
            ),
        )

        conn.execute(
            """
            INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
            VALUES (?, 'RECEPTION', ?, ?, 'found_demo_08', ?, 0, ?)
            """,
            (
                f"notif_{uuid.uuid4().hex[:8]}",
                f"Reception Handover Authorized: {code_08}",
                f"Hold 'White Library Smart Access Card' (Shelf A-04) for Rohan Verma upon verifying {code_08} + Student Roll No.",
                code_08,
                (now - timedelta(hours=6)).isoformat(),
            ),
        )
        conn.execute(
            """
            INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
            VALUES (?, 'CLAIMANT', ?, ?, 'found_demo_08', ?, 0, ?)
            """,
            (
                f"notif_{uuid.uuid4().hex[:8]}",
                f"Ready for Pickup — {code_08}",
                f"Rohan Verma's Library Smart Access Card is verified for pickup at College Reception using {code_08} (expires in 48h).",
                code_08,
                (now - timedelta(hours=6)).isoformat(),
            ),
        )

    logger.info("Seeded %d campus items and initial claims into %s", len(items), PRIVATE_ORIGINALS_DIR.parent)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    seed_database(force=True)
    print("Database initialized and seeded with 10 demo campus items.")
