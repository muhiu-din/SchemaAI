
import sqlite3
from pathlib import Path
from datetime import datetime, timezone


PROJECT_ROOT = Path(__file__).resolve().parents[2]
HISTORY_DIR = PROJECT_ROOT / "backend" / "data"
HISTORY_DIR.mkdir(parents=True, exist_ok=True)

HISTORY_DB = HISTORY_DIR / "query_history.db"


def get_history_connection():
    connection = sqlite3.connect(HISTORY_DB, timeout=10)
    connection.row_factory = sqlite3.Row

    connection.execute("""
        CREATE TABLE IF NOT EXISTS query_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            database_name TEXT NOT NULL,
            query TEXT NOT NULL,
            status TEXT NOT NULL,
            row_count INTEGER DEFAULT 0,
            execution_time_ms REAL DEFAULT 0,
            error_message TEXT,
            created_at TEXT NOT NULL
        )
    """)

    connection.commit()
    return connection


def save_query_history(
    database_name: str,
    query: str,
    status: str,
    row_count: int = 0,
    execution_time_ms: float = 0,
    error_message: str | None = None
):
    connection = get_history_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO query_history (
                database_name,
                query,
                status,
                row_count,
                execution_time_ms,
                error_message,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            database_name,
            query,
            status,
            row_count,
            execution_time_ms,
            error_message,
            datetime.now(timezone.utc).isoformat()
        ))

        connection.commit()
        return cursor.lastrowid

    finally:
        connection.close()


def get_query_history(
    database_name: str | None = None,
    limit: int = 50,
    offset: int = 0
):
    connection = get_history_connection()

    try:
        if database_name:
            rows = connection.execute("""
                SELECT *
                FROM query_history
                WHERE database_name = ?
                ORDER BY id DESC
                LIMIT ? OFFSET ?
            """, (database_name, limit, offset)).fetchall()
        else:
            rows = connection.execute("""
                SELECT *
                FROM query_history
                ORDER BY id DESC
                LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def delete_query_history(history_id: int):
    connection = get_history_connection()

    try:
        cursor = connection.execute(
            "DELETE FROM query_history WHERE id = ?",
            (history_id,)
        )

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


def clear_query_history(database_name: str | None = None):
    connection = get_history_connection()

    try:
        if database_name:
            cursor = connection.execute(
                "DELETE FROM query_history WHERE database_name = ?",
                (database_name,)
            )
        else:
            cursor = connection.execute(
                "DELETE FROM query_history"
            )

        connection.commit()
        return cursor.rowcount

    finally:
        connection.close()
