"""SQLite persistence layer, audit logging, claim expiry, and ChromaDB vector store."""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

import numpy as np

from app.config import CHROMA_DIR, DB_PATH

logger = logging.getLogger(__name__)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl_fragment: str) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_fragment}")


def init_db() -> None:
    """Create and migrate all SQLite tables cleanly."""
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS found_items (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                brand TEXT NOT NULL DEFAULT 'Unknown',
                primary_color TEXT NOT NULL DEFAULT 'Unknown',
                secondary_color TEXT NOT NULL DEFAULT 'None',
                visible_details TEXT NOT NULL,
                hidden_verification_facts TEXT NOT NULL,
                ocr_text TEXT NOT NULL DEFAULT '',
                masked_ocr_text TEXT NOT NULL DEFAULT '',
                location_found TEXT NOT NULL,
                found_timestamp TEXT NOT NULL,
                finder_name TEXT NOT NULL DEFAULT 'Anonymous Finder',
                finder_contact TEXT NOT NULL DEFAULT '',
                image_path TEXT NOT NULL,
                redacted_image_path TEXT NOT NULL,
                embedding_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'REPORTED_BY_FINDER',
                shelf_bin TEXT NOT NULL DEFAULT '',
                deposited_at TEXT,
                deposited_by TEXT,
                dispute_reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS lost_reports (
                id TEXT PRIMARY KEY,
                claimant_name TEXT NOT NULL,
                claimant_email TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '',
                location_lost TEXT NOT NULL,
                lost_timestamp TEXT NOT NULL,
                reference_image_path TEXT,
                embedding_json TEXT,
                status TEXT NOT NULL DEFAULT 'OPEN',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS verification_sessions (
                id TEXT PRIMARY KEY,
                found_item_id TEXT NOT NULL,
                lost_report_id TEXT,
                claimant_name TEXT NOT NULL,
                claimant_email TEXT NOT NULL DEFAULT '',
                claimant_key TEXT NOT NULL DEFAULT '',
                client_ip TEXT NOT NULL DEFAULT '',
                questions_json TEXT NOT NULL,
                answers_json TEXT,
                evaluation_json TEXT,
                passed INTEGER NOT NULL DEFAULT 0,
                locked INTEGER NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0,
                langgraph_thread_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'AWAITING_ANSWERS',
                created_at TEXT NOT NULL,
                FOREIGN KEY (found_item_id) REFERENCES found_items(id)
            );

            CREATE TABLE IF NOT EXISTS claims (
                id TEXT PRIMARY KEY,
                collection_code TEXT NOT NULL UNIQUE,
                qr_data_uri TEXT NOT NULL,
                found_item_id TEXT NOT NULL,
                lost_report_id TEXT,
                verification_session_id TEXT NOT NULL,
                claimant_name TEXT NOT NULL,
                claimant_email TEXT NOT NULL DEFAULT '',
                claimant_key TEXT NOT NULL DEFAULT '',
                student_roll_no TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'VERIFIED_FOR_PICKUP',
                pickup_instructions TEXT NOT NULL,
                reception_notes TEXT NOT NULL DEFAULT '',
                dispute_reason TEXT NOT NULL DEFAULT '',
                verified_at TEXT NOT NULL,
                expires_at TEXT NOT NULL DEFAULT '',
                handed_over_at TEXT,
                handed_over_by TEXT,
                FOREIGN KEY (found_item_id) REFERENCES found_items(id),
                FOREIGN KEY (verification_session_id) REFERENCES verification_sessions(id)
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                target_role TEXT NOT NULL DEFAULT 'ALL',
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                related_item_id TEXT,
                collection_code TEXT,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                item_id TEXT,
                claim_id TEXT,
                collection_code TEXT,
                student_roll_no TEXT,
                reception_staff_id TEXT,
                shelf_bin TEXT,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            """
        )

        # Safe additive migrations for pre-existing databases
        _ensure_column(conn, "found_items", "shelf_bin", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "found_items", "deposited_at", "TEXT")
        _ensure_column(conn, "found_items", "deposited_by", "TEXT")
        _ensure_column(conn, "found_items", "dispute_reason", "TEXT NOT NULL DEFAULT ''")

        _ensure_column(conn, "verification_sessions", "claimant_key", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "verification_sessions", "client_ip", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "verification_sessions", "locked", "INTEGER NOT NULL DEFAULT 0")

        _ensure_column(conn, "claims", "claimant_key", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "claims", "student_roll_no", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "claims", "dispute_reason", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "claims", "expires_at", "TEXT NOT NULL DEFAULT ''")

        # Prevent duplicate active VERIFIED_FOR_PICKUP claims on the same found_item_id
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_active_claim_per_item
            ON claims(found_item_id)
            WHERE status = 'VERIFIED_FOR_PICKUP'
            """
        )


def record_audit_log(
    conn: sqlite3.Connection,
    *,
    event_type: str,
    item_id: str | None = None,
    claim_id: str | None = None,
    collection_code: str | None = None,
    student_roll_no: str | None = None,
    reception_staff_id: str | None = None,
    shelf_bin: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Append an immutable custody/verification/handover event to audit_logs."""
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO audit_logs (
            id, event_type, item_id, claim_id, collection_code,
            student_roll_no, reception_staff_id, shelf_bin, details_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"aud_{uuid.uuid4().hex[:12]}",
            event_type,
            item_id,
            claim_id,
            collection_code,
            student_roll_no,
            reception_staff_id,
            shelf_bin,
            json.dumps(details or {}),
            now_iso,
        ),
    )


def expire_stale_claims() -> int:
    """Expire any VERIFIED_FOR_PICKUP claims past their 48-hour window and revert items to OPEN."""
    now_iso = datetime.now(timezone.utc).isoformat()
    expired_count = 0
    with db_session() as conn:
        stale_rows = conn.execute(
            """
            SELECT c.id, c.collection_code, c.found_item_id, c.claimant_name, f.title, f.shelf_bin
            FROM claims c
            JOIN found_items f ON c.found_item_id = f.id
            WHERE c.status = 'VERIFIED_FOR_PICKUP'
              AND c.expires_at != ''
              AND c.expires_at < ?
            """,
            (now_iso,),
        ).fetchall()

        for row in stale_rows:
            conn.execute(
                "UPDATE claims SET status = 'EXPIRED' WHERE id = ?",
                (row["id"],),
            )
            conn.execute(
                "UPDATE found_items SET status = 'OPEN' WHERE id = ? AND status = 'VERIFIED_FOR_PICKUP'",
                (row["found_item_id"],),
            )
            conn.execute(
                """
                INSERT INTO notifications (id, target_role, title, message, related_item_id, collection_code, is_read, created_at)
                VALUES (?, 'RECEPTION', ?, ?, ?, ?, 0, ?)
                """,
                (
                    f"notif_{uuid.uuid4().hex[:10]}",
                    f"Claim Expired — {row['collection_code']}",
                    f"48-hour pickup window expired for '{row['title']}' ({row['claimant_name']}). Item reverted to OPEN.",
                    row["found_item_id"],
                    row["collection_code"],
                    now_iso,
                ),
            )
            record_audit_log(
                conn,
                event_type="CLAIM_EXPIRED",
                item_id=row["found_item_id"],
                claim_id=row["id"],
                collection_code=row["collection_code"],
                shelf_bin=row["shelf_bin"],
                details={"reason": "48-hour pickup window elapsed", "claimant_name": row["claimant_name"]},
            )
            expired_count += 1
    return expired_count


class VectorStore:
    """ChromaDB persistent vector store with static-SQL NumPy cosine fallback."""

    def __init__(self) -> None:
        self._collection = None
        self._backend_name = "sqlite-numpy"
        try:
            import chromadb  # type: ignore
            from chromadb.config import Settings  # type: ignore

            client = chromadb.PersistentClient(
                path=str(CHROMA_DIR),
                settings=Settings(anonymized_telemetry=False),
            )
            self._collection = client.get_or_create_collection(
                name="found_items_clip",
                metadata={"hnsw:space": "cosine"},
                embedding_function=None,
            )
            self._backend_name = "chromadb"
            logger.info("VectorStore initialized with ChromaDB at %s", CHROMA_DIR)
        except Exception as exc:
            logger.warning(
                "ChromaDB unavailable (%s); using SQLite + NumPy cosine similarity fallback.",
                exc,
            )

    @property
    def backend_name(self) -> str:
        return self._backend_name

    def upsert_item(self, item_id: str, embedding: list[float], metadata: dict[str, Any]) -> None:
        if self._collection is not None:
            try:
                clean_meta = {k: str(v) if v is not None else "" for k, v in metadata.items()}
                self._collection.upsert(
                    ids=[item_id],
                    embeddings=[embedding],
                    metadatas=[clean_meta],
                )
            except Exception as exc:
                logger.warning("ChromaDB upsert failed (%s); SQLite copy remains authoritative.", exc)

    def query_similar(
        self,
        query_embedding: list[float],
        candidate_ids: list[str] | None = None,
        top_k: int = 10,
    ) -> list[tuple[str, float]]:
        """Return [(item_id, cosine_similarity)] sorted descending."""
        q = np.asarray(query_embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q))
        if q_norm > 0:
            q = q / q_norm

        if self._collection is not None and candidate_ids is None:
            try:
                count = self._collection.count()
                if count == 0:
                    return []
                res = self._collection.query(
                    query_embeddings=[q.tolist()],
                    n_results=min(top_k, count),
                )
                ids = (res.get("ids") or [[]])[0]
                distances = (res.get("distances") or [[]])[0]
                scored = [(item_id, max(0.0, min(1.0, 1.0 - float(dist)))) for item_id, dist in zip(ids, distances)]
                scored.sort(key=lambda x: x[1], reverse=True)
                return scored
            except Exception as exc:
                logger.warning("ChromaDB query failed (%s); falling back to NumPy scan.", exc)

        if candidate_ids is not None and not candidate_ids:
            return []

        candidate_set = set(candidate_ids) if candidate_ids is not None else None
        with db_session() as conn:
            rows = conn.execute("SELECT id, embedding_json FROM found_items").fetchall()

        results: list[tuple[str, float]] = []
        for row in rows:
            if candidate_set is not None and row["id"] not in candidate_set:
                continue
            vec = np.asarray(json.loads(row["embedding_json"]), dtype=np.float32)
            if vec.shape != q.shape:
                continue
            v_norm = float(np.linalg.norm(vec))
            sim = float(np.dot(q, vec / v_norm)) if v_norm > 0 else 0.0
            sim = max(0.0, min(1.0, sim))
            results.append((row["id"], sim))

        results.sort(key=lambda x: x[1], reverse=True)
        return results[:top_k]


vector_store = VectorStore()
