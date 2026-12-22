    
import re
import sqlite3

import os
import uuid

from pathlib import Path
from datetime import datetime
from sql_generator import (
    generate_database_sql,
    generate_table_sql,
    convert_data_type,
    quote_identifier
)


# Project storage directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATABASE_DIR = PROJECT_ROOT / "databases"

# Create storage directory if it doesn't exist
DATABASE_DIR.mkdir(parents=True, exist_ok=True)


def validate_database_name(database_name):

    if not isinstance(database_name, str):
        raise ValueError("Database name must be a string")

    if not re.fullmatch(r"[A-Za-z0-9_-]+", database_name):
        raise ValueError(
            "Invalid database name. Use letters, numbers, "
            "underscores and hyphens only."
        )

    return database_name


def get_database_path(database_name):

    database_name = validate_database_name(database_name)

    database_path = DATABASE_DIR / f"{database_name}.db"

    return database_path



def list_databases():
    databases = []

    for database_path in DATABASE_DIR.glob("*.db"):
        if "_backup_" in database_path.stem or "_before_restore_" in database_path.stem:
            continue

        databases.append({
            "name": database_path.stem,
            "filename": database_path.name,
            "size_bytes": database_path.stat().st_size,
        })

    return sorted(databases, key=lambda database: database["name"].lower())
    

def connect_database(database_name, read_only=True):

    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist"
        )

    if read_only:

        database_uri = database_path.resolve().as_uri() + "?mode=ro"

        connection = sqlite3.connect(
            database_uri,
            uri=True,
            timeout=5
        )

    else:

        connection = sqlite3.connect(
            database_path,
            timeout=5
        )

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def create_database(database_name, schema):

    database_path = get_database_path(database_name)

    # Prevent accidental overwriting
    if database_path.exists():
        raise FileExistsError(
            f"Database '{database_name}' already exists"
        )

    connection = None

    try:

        # Generate SQL from the supplied schema
        sql_statements = generate_database_sql(schema)

        if not sql_statements:
            raise ValueError("Schema contains no tables")

        # Create the new database
        connection = sqlite3.connect(database_path)

        connection.execute("PRAGMA foreign_keys = ON")

        # Execute all CREATE TABLE statements
        for sql in sql_statements:
            connection.execute(sql)

        # Check foreign-key integrity
        errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if errors:
            raise ValueError(
                f"Foreign key violations: {errors}"
            )

        connection.commit()

        return {
            "success": True,
            "database": database_name,
            "path": str(database_path),
            "tables_created": len(sql_statements)
        }

    except Exception:

        if connection:
            connection.rollback()

        # Remove incomplete database after a failed creation
        if database_path.exists():
            database_path.unlink()

        raise

    finally:

        if connection:
            connection.close()


def create_table(database_name, table):
    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    connection = sqlite3.connect(database_path, timeout=5)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        table_name = table.get("name")

        if not table_name:
            raise ValueError("Table name is required.")

        # Check whether the table already exists.
        existing_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if existing_table:
            raise ValueError(
                f"Table '{table_name}' already exists."
            )

        # Generate CREATE TABLE SQL using our existing generator.
        sql = generate_table_sql(table)

        connection.execute(sql)

        # Verify foreign-key integrity.
        errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if errors:
            raise ValueError(f"Foreign key errors: {errors}")

        connection.commit()

        return {
            "success": True,
            "database": database_name,
            "table": table_name,
            "message": "Table created successfully."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()



def delete_table(database_name, table_name):
    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    connection = sqlite3.connect(database_path, timeout=5)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        # Verify that the table exists.
        existing_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if existing_table is None:
            raise ValueError(f"Table '{table_name}' does not exist.")

        # Check whether another table references this table.
        all_tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()

        for existing in all_tables:
            other_table = existing[0]

            if other_table == table_name:
                continue

            quoted_other = '"' + other_table.replace('"', '""') + '"'

            foreign_keys = connection.execute(
                f"PRAGMA foreign_key_list({quoted_other})"
            ).fetchall()

            for foreign_key in foreign_keys:
                referenced_table = foreign_key[2]

                if referenced_table == table_name:
                    raise ValueError(
                        f"Cannot delete '{table_name}' because "
                        f"'{other_table}' references it."
                    )

        # Delete the table.
        quoted_table = '"' + table_name.replace('"', '""') + '"'

        connection.execute(f"DROP TABLE {quoted_table}")
        connection.commit()

        return {
            "success": True,
            "database": database_name,
            "table": table_name,
            "message": "Table deleted successfully."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def add_column(database_name, table_name, column):
    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    if not isinstance(column, dict):
        raise ValueError("Column definition must be an object.")

    column_name = column.get("name")
    data_type = column.get("data_type")
    nullable = column.get("nullable", True)

    if not isinstance(column_name, str):
        raise ValueError("Column name is required.")

    if not isinstance(data_type, str):
        raise ValueError("Column data type is required.")

    if not isinstance(nullable, bool):
        raise ValueError("nullable must be true or false.")

    # SQLite cannot add a new primary key or UNIQUE constraint
    # using ALTER TABLE ADD COLUMN.
    if column.get("primary_key", False):
        raise ValueError("Adding a primary key column is not supported.")

    if column.get("unique", False):
        raise ValueError("Adding a UNIQUE column is not supported.")

    if column.get("references_table") or column.get("references_column"):
        raise ValueError("Adding a foreign-key column is not supported.")

    connection = sqlite3.connect(database_path, timeout=5)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        # Verify the table exists.
        table = connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if table is None:
            raise ValueError(f"Table '{table_name}' does not exist.")

        # Retrieve existing columns.
        table_info = connection.execute(
            f"PRAGMA table_info({quote_identifier(table_name)})"
        ).fetchall()

        existing_columns = {item[1] for item in table_info}

        if column_name in existing_columns:
            raise ValueError(
                f"Column '{column_name}' already exists."
            )

        # A NOT NULL column without a default cannot be added
        # to a table that already contains records.
        row_count = connection.execute(
            f"SELECT COUNT(*) FROM {quote_identifier(table_name)}"
        ).fetchone()[0]

        if not nullable and row_count > 0:
            raise ValueError(
                "Cannot add a NOT NULL column to a non-empty table "
                "without providing a default value."
            )

        # Validate and convert the data type.
        sqlite_type = convert_data_type(data_type)

        definition = (
            f"{quote_identifier(column_name)} {sqlite_type}"
        )

        if not nullable:
            definition += " NOT NULL"

        # Add the column.
        connection.execute(
            f"ALTER TABLE {quote_identifier(table_name)} "
            f"ADD COLUMN {definition}"
        )

        connection.commit()

        return {
            "success": True,
            "database": database_name,
            "table": table_name,
            "column": column_name,
            "data_type": sqlite_type,
            "message": "Column added successfully."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def rename_column(database_name, table_name, old_column_name, new_column_name):
    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    # Validate both column identifiers.
    quoted_table = quote_identifier(table_name)
    quoted_old_column = quote_identifier(old_column_name)
    quoted_new_column = quote_identifier(new_column_name)

    if old_column_name == new_column_name:
        raise ValueError("New column name must be different.")

    connection = sqlite3.connect(database_path, timeout=5)

    try:
        # Verify that the table exists.
        table = connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if table is None:
            raise ValueError(f"Table '{table_name}' does not exist.")

        # Retrieve existing column names.
        table_info = connection.execute(
            f"PRAGMA table_info({quoted_table})"
        ).fetchall()

        existing_columns = {column[1] for column in table_info}

        if old_column_name not in existing_columns:
            raise ValueError(
                f"Column '{old_column_name}' does not exist."
            )

        if new_column_name in existing_columns:
            raise ValueError(
                f"Column '{new_column_name}' already exists."
            )

        # Rename the column.
        connection.execute(
            f"ALTER TABLE {quoted_table} "
            f"RENAME COLUMN {quoted_old_column} TO {quoted_new_column}"
        )

        connection.commit()

        return {
            "success": True,
            "database": database_name,
            "table": table_name,
            "old_column_name": old_column_name,
            "new_column_name": new_column_name,
            "message": "Column renamed successfully."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def inspect_table_schema(database_name, table_name):
    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    connection = connect_database(database_name, read_only=True)

    try:
        # Verify that the table exists and retrieve its CREATE statement.
        table = connection.execute(
            """
            SELECT name, sql
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if table is None:
            raise ValueError(
                f"Table '{table_name}' does not exist."
            )

        quoted_table = quote_identifier(table_name)

        # 1. Retrieve column information.
        table_info = connection.execute(
            f"PRAGMA table_info({quoted_table})"
        ).fetchall()

        columns = []

        for column in table_info:
            columns.append({
                "name": column[1],
                "data_type": column[2],
                "not_null": bool(column[3]),
                "default_value": column[4],
                "primary_key_position": column[5]
            })

        # 2. Retrieve foreign-key relationships.
        foreign_key_info = connection.execute(
            f"PRAGMA foreign_key_list({quoted_table})"
        ).fetchall()

        foreign_keys = []

        for foreign_key in foreign_key_info:
            foreign_keys.append({
                "id": foreign_key[0],
                "sequence": foreign_key[1],
                "referenced_table": foreign_key[2],
                "source_column": foreign_key[3],
                "referenced_column": foreign_key[4],
                "on_update": foreign_key[5],
                "on_delete": foreign_key[6],
                "match": foreign_key[7]
            })

        # 3. Retrieve indexes and unique constraints.
        index_info = connection.execute(
            f"PRAGMA index_list({quoted_table})"
        ).fetchall()

        indexes = []

        for index in index_info:
            index_name = index[1]
            quoted_index = quote_identifier(index_name)

            index_columns = connection.execute(
                f"PRAGMA index_info({quoted_index})"
            ).fetchall()

            indexes.append({
                "name": index_name,
                "unique": bool(index[2]),
                "origin": index[3],
                "partial": bool(index[4]),
                "columns": [
                    item[2] for item in index_columns
                ]
            })

        # 4. Retrieve triggers associated with this table.
        trigger_info = connection.execute(
            """
            SELECT name, sql
            FROM sqlite_master
            WHERE type = 'trigger' AND tbl_name = ?
            """,
            (table_name,)
        ).fetchall()

        triggers = [
            {
                "name": trigger[0],
                "sql": trigger[1]
            }
            for trigger in trigger_info
        ]

        return {
            "database": database_name,
            "table": table_name,
            "columns": columns,
            "foreign_keys": foreign_keys,
            "indexes": indexes,
            "triggers": triggers,
            "create_statement": table[1]
        }

    finally:
        connection.close()



def change_column_type(database_name, table_name, column_name, new_data_type):
    database_path = get_database_path(database_name)

    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    # Validate and convert the requested data type.
    sqlite_type = convert_data_type(new_data_type)

    # Validate SQL identifiers.
    quoted_table = quote_identifier(table_name)
    quote_identifier(column_name)

    connection = connect_database(database_name, read_only=False)

    try:
        # Foreign keys must be disabled BEFORE starting the transaction.
        # connect_database() enables them by default.
        connection.execute("PRAGMA foreign_keys = OFF")

        foreign_keys_disabled = (
            connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0] == 0
        )

        if not foreign_keys_disabled:
            raise RuntimeError(
                "Could not disable foreign-key enforcement."
            )

        # Acquire a write lock and begin the transaction.
        connection.execute("BEGIN IMMEDIATE")

        # Retrieve the original table definition.
        table = connection.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if table is None:
            raise ValueError(
                f"Table '{table_name}' does not exist."
            )

        original_sql = table[0] or ""
        upper_sql = original_sql.upper()

        # Reject table features that this initial migration
        # implementation cannot safely preserve.
        unsupported_features = [
            ("CHECK", r"\bCHECK\s*\("),
            ("COLLATE", r"\bCOLLATE\b"),
            ("AUTOINCREMENT", r"\bAUTOINCREMENT\b"),
            ("WITHOUT ROWID", r"\bWITHOUT\s+ROWID\b"),
            ("STRICT", r"\)\s*STRICT\b")
        ]

        import re

        for feature, pattern in unsupported_features:
            if re.search(pattern, upper_sql):
                raise ValueError(
                    "Cannot safely modify this table because "
                    f"it uses the unsupported feature: {feature}."
                )

        # This implementation does not yet reconstruct outgoing
        # foreign-key constraints defined inside the target table.
        outgoing_foreign_keys = connection.execute(
            f"PRAGMA foreign_key_list({quoted_table})"
        ).fetchall()

        if outgoing_foreign_keys:
            raise ValueError(
                "Cannot modify a table containing foreign keys. "
                "Preserving outgoing foreign-key constraints "
                "is not supported yet."
            )

        # Incoming foreign keys are allowed.
        # They will be validated before the transaction commits.

        # Reject triggers attached directly to the target table.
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
                "Cannot modify a table containing triggers."
            )

        # Retrieve the existing column definitions.
        table_info = connection.execute(
            f"PRAGMA table_info({quoted_table})"
        ).fetchall()

        if not table_info:
            raise ValueError(
                f"Could not inspect table '{table_name}'."
            )

        columns = [item[1] for item in table_info]

        if column_name not in columns:
            raise ValueError(
                f"Column '{column_name}' does not exist."
            )

        # Check for generated or hidden columns.
        extended_info = connection.execute(
            f"PRAGMA table_xinfo({quoted_table})"
        ).fetchall()

        if any(item[6] != 0 for item in extended_info):
            raise ValueError(
                "Cannot modify tables containing generated "
                "or hidden columns."
            )

        # Retrieve index metadata.
        index_list = connection.execute(
            f"PRAGMA index_list({quoted_table})"
        ).fetchall()

        unique_constraints = []
        custom_indexes = []

        for index in index_list:
            index_name = index[1]
            is_partial = bool(index[4])
            origin = index[3]

            quoted_index = quote_identifier(index_name)

            index_columns = connection.execute(
                f"PRAGMA index_info({quoted_index})"
            ).fetchall()

            index_column_names = [
                item[2] for item in index_columns
            ]

            # Expression indexes and partial indexes cannot
            # be reconstructed safely by this implementation.
            if (
                is_partial
                or not index_column_names
                or any(name is None for name in index_column_names)
            ):
                raise ValueError(
                    f"Cannot safely preserve index '{index_name}'."
                )

            # origin 'u' represents a UNIQUE constraint.
            if origin == "u":
                unique_constraints.append(index_column_names)

            # origin 'c' represents a custom CREATE INDEX.
            elif origin == "c":
                index_sql = connection.execute(
                    """
                    SELECT sql
                    FROM sqlite_master
                    WHERE type = 'index' AND name = ?
                    """,
                    (index_name,)
                ).fetchone()

                if index_sql and index_sql[0]:
                    custom_indexes.append(index_sql[0])

        # Generate a unique temporary table name.
        temp_table = f"schemaai_temp_{table_name}"
        quoted_temp = quote_identifier(temp_table)

        existing_temp = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (temp_table,)
        ).fetchone()

        if existing_temp:
            raise ValueError(
                f"Temporary table '{temp_table}' already exists."
            )

        # Reconstruct column definitions.
        definitions = []
        primary_keys = []

        for item in table_info:
            name = item[1]
            data_type = item[2]
            not_null = bool(item[3])
            default_value = item[4]
            primary_key_position = item[5]

            # Change only the requested column's data type.
            if name == column_name:
                data_type = sqlite_type

            definition = (
                f"{quote_identifier(name)} {data_type or ''}"
            ).rstrip()

            if not_null:
                definition += " NOT NULL"

            if default_value is not None:
                definition += f" DEFAULT {default_value}"

            if primary_key_position:
                primary_keys.append(
                    (primary_key_position, name)
                )

            definitions.append(definition)

        # Preserve primary-key constraints.
        if primary_keys:
            primary_keys.sort()

            if len(primary_keys) == 1:
                pk_name = primary_keys[0][1]

                for index, item in enumerate(table_info):
                    if item[1] == pk_name:
                        definitions[index] += " PRIMARY KEY"
                        break

            else:
                pk_columns = ", ".join(
                    quote_identifier(name)
                    for _, name in primary_keys
                )

                definitions.append(
                    f"PRIMARY KEY ({pk_columns})"
                )

        # Preserve UNIQUE constraints.
        for constraint in unique_constraints:
            quoted_columns = ", ".join(
                quote_identifier(name)
                for name in constraint
            )

            definitions.append(
                f"UNIQUE ({quoted_columns})"
            )

        # Create the replacement table.
        create_sql = (
            f"CREATE TABLE {quoted_temp} ("
            + ", ".join(definitions)
            + ")"
        )

        connection.execute(create_sql)

        # Copy existing records into the replacement table.
        quoted_columns = ", ".join(
            quote_identifier(name)
            for name in columns
        )

        connection.execute(
            f"""
            INSERT INTO {quoted_temp} ({quoted_columns})
            SELECT {quoted_columns}
            FROM {quoted_table}
            """
        )

        # Drop the original table.
        # Foreign-key enforcement is temporarily disabled.
        connection.execute(
            f"DROP TABLE {quoted_table}"
        )

        # Rename the replacement table to the original name.
        connection.execute(
            f"ALTER TABLE {quoted_temp} RENAME TO {quoted_table}"
        )

        # Restore custom indexes.
        for index_sql in custom_indexes:
            connection.execute(index_sql)

        # Check database integrity.
        integrity_result = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        if not integrity_result or integrity_result[0] != "ok":
            raise ValueError(
                f"Database integrity check failed: {integrity_result}"
            )

        # Check ALL foreign-key relationships in the database.
        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_key_errors:
            raise ValueError(
                "Foreign-key integrity check failed: "
                f"{foreign_key_errors}"
            )

        # Commit only after both integrity checks pass.
        connection.commit()

        # Restore foreign-key enforcement for this connection.
        connection.execute("PRAGMA foreign_keys = ON")

        return {
            "success": True,
            "database": database_name,
            "table": table_name,
            "column": column_name,
            "new_data_type": sqlite_type,
            "message": "Column data type changed successfully."
        }

    except Exception:
        # Undo all table changes if anything fails.
        connection.rollback()

        # Restore foreign-key enforcement.
        connection.execute("PRAGMA foreign_keys = ON")

        raise

    finally:
        connection.close()


def delete_database(database_name: str):
    database_path = get_database_path(database_name)

    if not database_path.exists():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    if not database_path.is_file():
        raise ValueError("The requested database path is not a file.")

    try:
        # Verify that this is a valid SQLite database.
        connection = sqlite3.connect(
            database_path.as_uri() + "?mode=rw",
            uri=True,
            timeout=5
        )

        try:
            result = connection.execute("PRAGMA quick_check").fetchone()

            if not result or result[0] != "ok":
                raise ValueError("Database integrity check failed.")

            # Attempt to acquire a write lock.
            connection.execute("BEGIN EXCLUSIVE")
            connection.rollback()

        finally:
            connection.close()

        database_path.unlink()

        return {
            "success": True,
            "database": database_name,
            "message": "Database deleted successfully."
        }

    except sqlite3.OperationalError as error:
        raise ValueError(
            f"Database is locked or inaccessible: {error}"
        )


def backup_database(database_name: str):
    source_path = get_database_path(database_name)

    if not source_path.exists():
        raise FileNotFoundError(
            f"Database '{database_name}' does not exist."
        )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"{database_name}_backup_{timestamp}"

    backup_path = get_database_path(backup_name)

    source_connection = None
    backup_connection = None

    try:
        source_connection = sqlite3.connect(
            source_path.as_uri() + "?mode=ro",
            uri=True,
            timeout=10
        )

        backup_connection = sqlite3.connect(
            backup_path,
            timeout=10
        )

        source_connection.backup(backup_connection)

        result = backup_connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        if not result or result[0] != "ok":
            raise ValueError("Backup integrity check failed.")

        backup_connection.commit()

        return {
            "success": True,
            "original_database": database_name,
            "backup_database": backup_name,
            "backup_filename": backup_path.name,
            "backup_size_bytes": backup_path.stat().st_size,
            "message": "Database backup created successfully."
        }

    except Exception:
        if backup_connection:
            backup_connection.close()
            backup_connection = None

        if backup_path.exists():
            backup_path.unlink()

        raise

    finally:
        if source_connection:
            source_connection.close()

        if backup_connection:
            backup_connection.close()


def restore_database(
    backup_database_name: str,
    target_database_name: str,
    confirm_overwrite: bool = False
):
    backup_path = get_database_path(backup_database_name)
    target_path = get_database_path(target_database_name)

    if not backup_path.exists():
        raise FileNotFoundError(
            f"Backup database '{backup_database_name}' does not exist."
        )

    if backup_path.resolve() == target_path.resolve():
        raise ValueError(
            "Source backup and destination database cannot be the same."
        )

    if target_path.exists() and not confirm_overwrite:
        raise ValueError(
            "Destination already exists. Set confirm_overwrite=true "
            "to replace it."
        )

    temporary_path = target_path.with_name(
        f".{target_path.stem}_{uuid.uuid4().hex}_restore.db"
    )

    source_connection = None
    temporary_connection = None

    try:
        source_connection = sqlite3.connect(
            backup_path.as_uri() + "?mode=ro",
            uri=True,
            timeout=10
        )

        temporary_connection = sqlite3.connect(
            temporary_path,
            timeout=10
        )

        source_connection.backup(temporary_connection)

        integrity = temporary_connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        if not integrity or integrity[0] != "ok":
            raise ValueError("Backup integrity check failed.")

        foreign_key_violations = temporary_connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_key_violations:
            raise ValueError(
                "Backup contains foreign-key violations."
            )

        temporary_connection.close()
        temporary_connection = None

        source_connection.close()
        source_connection = None

        # Atomically replace the destination after successful validation.
        os.replace(temporary_path, target_path)

        return {
            "success": True,
            "backup_database": backup_database_name,
            "restored_database": target_database_name,
            "message": "Database restored successfully."
        }

    except Exception:
        raise

    finally:
        if source_connection:
            source_connection.close()

        if temporary_connection:
            temporary_connection.close()

        if temporary_path.exists():
            temporary_path.unlink()


def get_database_schema(database_name: str):
    connection = connect_database(database_name, read_only=True)

    try:
        tables = connection.execute("""
            SELECT name, sql
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()

        schema_tables = []

        for table_name, create_statement in tables:
            quoted_table = quote_identifier(table_name)

            # Retrieve column definitions.
            column_rows = connection.execute(
                f"PRAGMA table_info({quoted_table})"
            ).fetchall()

            columns = []

            for column in column_rows:
                columns.append({
                    "name": column[1],
                    "data_type": column[2],
                    "not_null": bool(column[3]),
                    "default_value": column[4],
                    "primary_key_position": column[5]
                })

            # Retrieve foreign-key relationships.
            foreign_key_rows = connection.execute(
                f"PRAGMA foreign_key_list({quoted_table})"
            ).fetchall()

            foreign_keys = [
                {
                    "id": fk[0],
                    "sequence": fk[1],
                    "referenced_table": fk[2],
                    "source_column": fk[3],
                    "referenced_column": fk[4],
                    "on_update": fk[5],
                    "on_delete": fk[6]
                }
                for fk in foreign_key_rows
            ]

            # Retrieve indexes and their columns.
            index_rows = connection.execute(
                f"PRAGMA index_list({quoted_table})"
            ).fetchall()

            indexes = []

            for index in index_rows:
                index_name = index[1]

                index_columns = connection.execute(
                    f"PRAGMA index_info({quote_identifier(index_name)})"
                ).fetchall()

                indexes.append({
                    "name": index_name,
                    "unique": bool(index[2]),
                    "origin": index[3],
                    "partial": bool(index[4]),
                    "columns": [
                        item[2]
                        for item in index_columns
                    ]
                })

            schema_tables.append({
                "name": table_name,
                "columns": columns,
                "foreign_keys": foreign_keys,
                "indexes": indexes,
                "create_statement": create_statement
            })

        return {
            "database": database_name,
            "table_count": len(schema_tables),
            "tables": schema_tables
        }

    finally:
        connection.close()
