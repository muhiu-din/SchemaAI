
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4


PROJECT_ROOT = Path(__file__).resolve().parents[2]

CHAT_DATA_DIR = PROJECT_ROOT / "backend" / "data"
CHAT_DATA_DIR.mkdir(parents=True, exist_ok=True)

CHAT_DATABASE = CHAT_DATA_DIR / "chat_sessions.db"


def get_connection():
    connection = sqlite3.connect(
        str(CHAT_DATABASE),
        timeout=10
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def get_current_time():
    return datetime.now(timezone.utc).isoformat()


def initialize_chat_storage():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id TEXT PRIMARY KEY,
                database_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,

                FOREIGN KEY(session_id)
                    REFERENCES chat_sessions(session_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_chat_messages_session
            ON chat_messages(session_id, id)
        """)

        connection.commit()

    finally:
        connection.close()


def create_chat_session(database_name):
    session_id = str(uuid4())
    current_time = get_current_time()

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO chat_sessions (
                session_id,
                database_name,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            session_id,
            database_name,
            current_time,
            current_time
        ))

        connection.commit()

        return get_chat_session(session_id)

    finally:
        connection.close()


def get_chat_session(session_id):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT *
            FROM chat_sessions
            WHERE session_id = ?
        """, (session_id,)).fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


def list_chat_sessions(database_name=None):
    connection = get_connection()

    try:
        if database_name:
            rows = connection.execute("""
                SELECT session_id, database_name, created_at, updated_at,
                    COALESCE((
                        SELECT substr(content, 1, 64)
                        FROM chat_messages
                        WHERE chat_messages.session_id = chat_sessions.session_id
                            AND role = 'user'
                        ORDER BY id ASC
                        LIMIT 1
                    ), 'New chat') AS title
                FROM chat_sessions
                WHERE database_name = ?
                ORDER BY updated_at DESC
            """, (database_name,)).fetchall()
        else:
            rows = connection.execute("""
                SELECT session_id, database_name, created_at, updated_at,
                    COALESCE((
                        SELECT substr(content, 1, 64)
                        FROM chat_messages
                        WHERE chat_messages.session_id = chat_sessions.session_id
                            AND role = 'user'
                        ORDER BY id ASC
                        LIMIT 1
                    ), 'New chat') AS title
                FROM chat_sessions
                ORDER BY updated_at DESC
            """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def get_chat_messages(session_id):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT id, role, content, created_at
            FROM chat_messages
            WHERE session_id = ?
            ORDER BY id ASC
        """, (session_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def save_chat_messages(session_id, messages):
    if not messages:
        return

    current_time = get_current_time()
    prepared_messages = []

    for message in messages:
        role = message.get("role")
        content = message.get("content")

        if role not in {"user", "assistant"}:
            raise ValueError("Invalid message role.")

        if not isinstance(content, str):
            raise ValueError("Message content must be text.")

        prepared_messages.append((
            session_id,
            role,
            content,
            current_time
        ))

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        session_exists = connection.execute("""
            SELECT 1
            FROM chat_sessions
            WHERE session_id = ?
        """, (session_id,)).fetchone()

        if not session_exists:
            raise ValueError("Chat session does not exist.")

        connection.executemany("""
            INSERT INTO chat_messages (
                session_id,
                role,
                content,
                created_at
            )
            VALUES (?, ?, ?, ?)
        """, prepared_messages)

        connection.execute("""
            UPDATE chat_sessions
            SET updated_at = ?
            WHERE session_id = ?
        """, (current_time, session_id))

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def delete_chat_session(session_id):
    connection = get_connection()

    try:
        cursor = connection.execute("""
            DELETE FROM chat_sessions
            WHERE session_id = ?
        """, (session_id,))

        connection.commit()

        return cursor.rowcount > 0

    finally:
        connection.close()


# Initialize storage when this module is imported.
initialize_chat_storage()
