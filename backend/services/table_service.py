
import sqlite3

from backend.services.database_service import connect_database
from sql_generator import quote_identifier


def rename_table(database_name: str, old_table_name: str, new_table_name: str):
    if not new_table_name.strip():
        raise ValueError("New table name cannot be empty.")

    # Validate both identifiers.
    old_table = quote_identifier(old_table_name)
    new_table = quote_identifier(new_table_name)

    with connect_database(database_name, read_only=False) as connection:
        if sqlite3.sqlite_version_info < (3, 25, 0):
            raise ValueError("SQLite 3.25.0 or newer is required.")

        try:
            connection.execute("BEGIN IMMEDIATE")

            tables = {
                row[0]
                for row in connection.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    AND name NOT LIKE 'sqlite_%'
                    """
                ).fetchall()
            }

            if old_table_name not in tables:
                raise ValueError(f"Table '{old_table_name}' does not exist.")

            if new_table_name in tables:
                raise ValueError(f"Table '{new_table_name}' already exists.")

            connection.execute(
                f"ALTER TABLE {old_table} RENAME TO {new_table}"
            )

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if violations:
                raise ValueError(
                    "Foreign-key validation failed after renaming."
                )

            connection.commit()

            return {
                "success": True,
                "database": database_name,
                "old_table_name": old_table_name,
                "new_table_name": new_table_name,
                "message": "Table renamed successfully."
            }

        except Exception:
            connection.rollback()
            raise
