"""SQLite database schema, password hashing, and CRUD helpers."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from backend.config import DB_PATH, ensure_directories

DEFAULT_SETTINGS: dict[str, str] = {
    "face_match_threshold": "0.40",
    "card_to_live_threshold": "0.36",
    "card_to_ref_threshold": "0.36",
    "aio_enabled": "false",
    "aio_username": "",
    "aio_key": "",
    "aio_feed_prefix": "id-detector",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    computed = hash_password(password, salt)
    return hmac.compare_digest(computed, stored_hash)


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    ensure_directories()
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin', 'security')),
                full_name TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                department TEXT NOT NULL DEFAULT '',
                role_type TEXT NOT NULL DEFAULT 'Student',
                face_image_path TEXT NOT NULL,
                id_card_image_path TEXT NOT NULL DEFAULT '',
                generated_card_path TEXT NOT NULL DEFAULT '',
                face_embedding TEXT NOT NULL,
                card_face_embedding TEXT NOT NULL DEFAULT '',
                qr_token TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scan_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operator_username TEXT NOT NULL,
                matched_student_id TEXT NOT NULL DEFAULT '',
                matched_name TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                reason TEXT NOT NULL,
                live_vs_ref_score REAL NOT NULL DEFAULT 0.0,
                card_vs_ref_score REAL NOT NULL DEFAULT 0.0,
                live_vs_card_score REAL NOT NULL DEFAULT 0.0,
                qr_verified TEXT NOT NULL DEFAULT 'N/A',
                card_visual_score REAL NOT NULL DEFAULT 0.0,
                live_snapshot_path TEXT NOT NULL DEFAULT '',
                card_snapshot_path TEXT NOT NULL DEFAULT '',
                adafruit_synced TEXT NOT NULL DEFAULT 'disabled',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        # Seed default admin (admin / admin) if no admin exists yet
        existing_admin = conn.execute(
            "SELECT id FROM users WHERE role = 'admin' LIMIT 1"
        ).fetchone()
        if not existing_admin:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, role, full_name, is_active, created_at)
                VALUES (?, ?, 'admin', 'System Administrator', 1, ?)
                """,
                ("admin", hash_password("admin"), utc_now_iso()),
            )

        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
                (key, value),
            )


def get_settings() -> dict[str, str]:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        merged = dict(DEFAULT_SETTINGS)
        for row in rows:
            merged[row["key"]] = row["value"]
        return merged


def update_settings(updates: dict[str, Any]) -> dict[str, str]:
    with get_conn() as conn:
        for key, val in updates.items():
            if key in DEFAULT_SETTINGS:
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value) VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (key, str(val)),
                )
    return get_settings()


def get_user_by_username(username: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
        return dict(row) if row else None


def list_operators() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, username, role, full_name, is_active, created_at
            FROM users
            WHERE role = 'security'
            ORDER BY id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def create_operator(username: str, password: str, full_name: str = "") -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (username, password_hash, role, full_name, is_active, created_at)
            VALUES (?, ?, 'security', ?, 1, ?)
            """,
            (username.strip(), hash_password(password), full_name.strip() or username.strip(), now),
        )
        row = conn.execute(
            "SELECT id, username, role, full_name, is_active, created_at FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
        return dict(row)


def update_operator(
    username: str, new_password: str | None = None, is_active: bool | None = None, full_name: str | None = None
) -> dict[str, Any] | None:
    with get_conn() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username = ? AND role = 'security'", (username,)
        ).fetchone()
        if not user:
            return None
        if new_password:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE username = ?",
                (hash_password(new_password), username),
            )
        if is_active is not None:
            conn.execute(
                "UPDATE users SET is_active = ? WHERE username = ?",
                (1 if is_active else 0, username),
            )
        if full_name is not None:
            conn.execute(
                "UPDATE users SET full_name = ? WHERE username = ?",
                (full_name.strip(), username),
            )
        updated = conn.execute(
            "SELECT id, username, role, full_name, is_active, created_at FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return dict(updated) if updated else None


def delete_operator(username: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM users WHERE username = ? AND role = 'security'", (username,)
        )
        return cur.rowcount > 0


def reset_admin_password(new_password: str, target_username: str = "admin") -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ? WHERE username = ? AND role = 'admin'",
            (hash_password(new_password), target_username),
        )
        if cur.rowcount == 0:
            # Fallback to first admin account if username was changed
            admin = conn.execute("SELECT username FROM users WHERE role = 'admin' LIMIT 1").fetchone()
            if not admin:
                return False
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE username = ?",
                (hash_password(new_password), admin["username"]),
            )
        return True


def change_user_password(username: str, new_password: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ? WHERE username = ?",
            (hash_password(new_password), username),
        )
        return cur.rowcount > 0


def upsert_student(
    student_id: str,
    name: str,
    department: str,
    role_type: str,
    face_image_path: str,
    id_card_image_path: str,
    generated_card_path: str,
    face_embedding: list[float],
    card_face_embedding: list[float] | None,
    qr_token: str,
) -> dict[str, Any]:
    now = utc_now_iso()
    emb_json = json.dumps(face_embedding)
    card_emb_json = json.dumps(card_face_embedding) if card_face_embedding else ""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO students (
                student_id, name, department, role_type,
                face_image_path, id_card_image_path, generated_card_path,
                face_embedding, card_face_embedding, qr_token, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id) DO UPDATE SET
                name = excluded.name,
                department = excluded.department,
                role_type = excluded.role_type,
                face_image_path = excluded.face_image_path,
                id_card_image_path = excluded.id_card_image_path,
                generated_card_path = excluded.generated_card_path,
                face_embedding = excluded.face_embedding,
                card_face_embedding = excluded.card_face_embedding,
                qr_token = excluded.qr_token,
                created_at = excluded.created_at
            """,
            (
                student_id.strip(),
                name.strip(),
                department.strip(),
                role_type.strip() or "Student",
                face_image_path,
                id_card_image_path,
                generated_card_path,
                emb_json,
                card_emb_json,
                qr_token,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM students WHERE student_id = ?", (student_id.strip(),)
        ).fetchone()
        return dict(row)


def list_students(include_embeddings: bool = False) -> list[dict[str, Any]]:
    cols = "*" if include_embeddings else (
        "id, student_id, name, department, role_type, face_image_path, "
        "id_card_image_path, generated_card_path, qr_token, created_at"
    )
    with get_conn() as conn:
        rows = conn.execute(f"SELECT {cols} FROM students ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def get_student(student_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM students WHERE student_id = ?", (student_id.strip(),)
        ).fetchone()
        return dict(row) if row else None


def count_students() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM students").fetchone()
        return int(row["cnt"])


def delete_student(student_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM students WHERE student_id = ?", (student_id.strip(),)
        ).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM students WHERE student_id = ?", (student_id.strip(),))
        return dict(row)


def clear_all_students() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM students").fetchall()
        conn.execute("DELETE FROM students")
        return [dict(r) for r in rows]


def insert_scan_log(entry: dict[str, Any]) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO scan_logs (
                operator_username, matched_student_id, matched_name,
                status, reason, live_vs_ref_score, card_vs_ref_score,
                live_vs_card_score, qr_verified, card_visual_score,
                live_snapshot_path, card_snapshot_path, adafruit_synced, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.get("operator_username", "unknown"),
                entry.get("matched_student_id", ""),
                entry.get("matched_name", ""),
                entry["status"],
                entry["reason"],
                float(entry.get("live_vs_ref_score", 0.0)),
                float(entry.get("card_vs_ref_score", 0.0)),
                float(entry.get("live_vs_card_score", 0.0)),
                str(entry.get("qr_verified", "N/A")),
                float(entry.get("card_visual_score", 0.0)),
                entry.get("live_snapshot_path", ""),
                entry.get("card_snapshot_path", ""),
                entry.get("adafruit_synced", "disabled"),
                entry.get("created_at", utc_now_iso()),
            ),
        )
        return int(cur.lastrowid)


def update_scan_log_adafruit(log_id: int, sync_status: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE scan_logs SET adafruit_synced = ? WHERE id = ?",
            (sync_status, log_id),
        )


def list_scan_logs(limit: int = 50) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM scan_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
