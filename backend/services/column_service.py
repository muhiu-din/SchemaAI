
import re
import sqlite3

from backend.services.database_service import (
    connect_database,
    get_database_path
)

from sql_generator import quote_identifier


def delete_column(database_name, table_name, column_name):
    """
    Safely delete a column from a SQLite table.

    Checks dependencies before modifying the schema.
    Uses a transaction and verifies database integrity.
    """

    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    quoted_table = quote_identifier(table_name)
    quoted_column = quote_identifier(column_name)

    # SQLite supports DROP COLUMN from version 3.35.0.
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise ValueError(
            "Column deletion requires SQLite 3.35.0 or newer. "
            f"Current version: {sqlite3.sqlite_version}"
        )

    connection = connect_database(
        database_name,
        read_only=False
    )

    try:
        # Start a transaction and acquire a write lock.
        connection.execute("BEGIN IMMEDIATE")

        # 1. Verify that the table exists.
        table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if table is None:
            raise ValueError(
                f"Table '{table_name}' does not exist."
            )

        # 2. Retrieve column information.
        table_info = connection.execute(
            f"PRAGMA table_info({quoted_table})"
        ).fetchall()

        existing_columns = {
            item[1] for item in table_info
        }

        if column_name not in existing_columns:
            raise ValueError(
                f"Column '{column_name}' does not exist."
            )

        # 3. Do not allow deleting a primary-key column.
        target_column = next(
            item for item in table_info
            if item[1] == column_name
        )

        if target_column[5] > 0:
            raise ValueError(
                "Cannot delete a primary-key column."
            )

        # 4. Check generated or hidden columns.
        extended_info = connection.execute(
            f"PRAGMA table_xinfo({quoted_table})"
        ).fetchall()

        target_extended = next(
            item for item in extended_info
            if item[1] == column_name
        )

        if target_extended[6] != 0:
            raise ValueError(
                "Cannot delete a generated or hidden column."
            )

        # 5. Check outgoing foreign keys.
        outgoing_foreign_keys = connection.execute(
            f"PRAGMA foreign_key_list({quoted_table})"
        ).fetchall()

        for foreign_key in outgoing_foreign_keys:
            source_column = foreign_key[3]

            if source_column == column_name:
                raise ValueError(
                    "Cannot delete this column because it is "
                    "used by a foreign-key constraint."
                )

        # 6. Check incoming foreign-key references from other tables.
        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()

        for item in tables:
            other_table = item[0]

            other_quoted = quote_identifier(other_table)

            foreign_keys = connection.execute(
                f"PRAGMA foreign_key_list({other_quoted})"
            ).fetchall()

            for foreign_key in foreign_keys:
                referenced_table = foreign_key[2]
                referenced_column = foreign_key[4]

                if referenced_table == table_name:
                    # An omitted referenced column means the
                    # referenced table's primary key.
                    if (
                        referenced_column == column_name
                        or (
                            referenced_column is None
                            and target_column[5] > 0
                        )
                    ):
                        raise ValueError(
                            f"Cannot delete this column because "
                            f"'{other_table}' references it."
                        )

        # 7. Check indexes and UNIQUE constraints.
        indexes = connection.execute(
            f"PRAGMA index_list({quoted_table})"
        ).fetchall()

        for index in indexes:
            index_name = index[1]
            quoted_index = quote_identifier(index_name)

            index_columns = connection.execute(
                f"PRAGMA index_info({quoted_index})"
            ).fetchall()

            indexed_columns = [
                item[2] for item in index_columns
            ]

            if column_name in indexed_columns:
                raise ValueError(
                    f"Cannot delete this column because it is "
                    f"used by index or UNIQUE constraint '{index_name}'."
                )

        # 8. Conservatively reject tables with triggers.
        triggers = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'trigger' AND tbl_name = ?
            """,
            (table_name,)
        ).fetchall()

        if triggers:
            raise ValueError(
                "Cannot delete a column from a table with triggers. "
                "Remove or update the triggers first."
            )

        # 9. Check views for references to the column.
        views = connection.execute(
            """
            SELECT name, sql
            FROM sqlite_master
            WHERE type = 'view' AND sql IS NOT NULL
            """
        ).fetchall()

        column_pattern = re.compile(
            r"(?<![A-Za-z0-9_])"
            + re.escape(column_name)
            + r"(?![A-Za-z0-9_])",
            re.IGNORECASE
        )

        for view_name, view_sql in views:
            if column_pattern.search(view_sql):
                raise ValueError(
                    f"Cannot safely delete this column because "
                    f"view '{view_name}' may depend on it."
                )

        # 10. Delete the column.
        connection.execute(
            f"ALTER TABLE {quoted_table} "
            f"DROP COLUMN {quoted_column}"
        )

        # 11. Verify database integrity.
        integrity_result = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        if not integrity_result or integrity_result[0] != "ok":
            raise ValueError(
                "Database integrity check failed."
            )

        # 12. Verify foreign-key integrity.
        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_key_errors:
            raise ValueError(
                "Foreign-key integrity check failed: "
                f"{foreign_key_errors}"
            )

        # Commit only after all checks pass.
        connection.commit()

        return {
            "success": True,
            "database": database_name,
            "table": table_name,
            "deleted_column": column_name,
            "message": "Column deleted successfully."
        }

    except sqlite3.OperationalError as error:
        connection.rollback()

        raise ValueError(
            f"SQLite could not delete the column: {error}"
        ) from error

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
