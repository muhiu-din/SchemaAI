
import csv
import io
import sqlite3

from backend.services.database_service import connect_database
from sql_generator import quote_identifier


MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_ROWS = 10_000


def import_table_csv(
    database_name: str,
    table_name: str,
    csv_content: bytes
):
    if not csv_content:
        raise ValueError("CSV file is empty.")

    if len(csv_content) > MAX_FILE_SIZE:
        raise ValueError("CSV file cannot exceed 10 MB.")

    try:
        content = csv_content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("CSV file must use UTF-8 encoding.")

    reader = csv.DictReader(io.StringIO(content, newline=""))

    if not reader.fieldnames:
        raise ValueError("CSV must contain a header row.")

    headers = [header.strip() if header else "" for header in reader.fieldnames]

    if not all(headers):
        raise ValueError("CSV contains an empty column name.")

    if len(headers) != len(set(headers)):
        raise ValueError("CSV contains duplicate column names.")

    connection = connect_database(database_name, read_only=False)

    try:
        table_exists = connection.execute(
            """
            SELECT 1
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,)
        ).fetchone()

        if not table_exists:
            raise ValueError(f"Table '{table_name}' does not exist.")

        table_info = connection.execute(
            f"PRAGMA table_info({quote_identifier(table_name)})"
        ).fetchall()

        table_columns = {column[1] for column in table_info}

        unknown_columns = set(headers) - table_columns

        if unknown_columns:
            raise ValueError(
                f"Unknown CSV columns: {', '.join(sorted(unknown_columns))}"
            )

        if not headers:
            raise ValueError("CSV must contain at least one column.")

        rows = []

        for row_number, row in enumerate(reader, start=2):
            if row_number > MAX_ROWS + 1:
                raise ValueError(
                    f"CSV cannot contain more than {MAX_ROWS} records."
                )

            if None in row:
                raise ValueError(
                    f"Row {row_number} contains more values than the header."
                )

            values = [row.get(header) for header in reader.fieldnames]

            if any(value is None for value in values):
                raise ValueError(
                    f"Row {row_number} has missing values."
                )

            rows.append(tuple(values))

        if not rows:
            raise ValueError("CSV contains no data records.")

        quoted_columns = ", ".join(
            quote_identifier(column) for column in headers
        )

        placeholders = ", ".join("?" for _ in headers)

        sql = (
            f"INSERT INTO {quote_identifier(table_name)} "
            f"({quoted_columns}) VALUES ({placeholders})"
        )

        connection.execute("BEGIN")
        connection.executemany(sql, rows)
        connection.commit()

        return {
            "success": True,
            "database": database_name,
            "table": table_name,
            "imported_rows": len(rows),
            "columns": headers,
            "message": "CSV data imported successfully."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
