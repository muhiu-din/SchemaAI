
import csv
import io
import json

from backend.services.database_service import connect_database
from sql_generator import quote_identifier


def export_table_data(
    database_name: str,
    table_name: str,
    export_format: str
):
    if export_format not in {"csv", "json"}:
        raise ValueError("Export format must be csv or json.")

    connection = connect_database(database_name, read_only=True)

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

        safe_table_name = quote_identifier(table_name)

        cursor = connection.cursor()
        cursor.execute(f"SELECT * FROM {safe_table_name}")

        columns = [description[0] for description in cursor.description]

    except Exception:
        connection.close()
        raise

    def generate():
        try:
            if export_format == "csv":
                buffer = io.StringIO()
                writer = csv.writer(buffer)

                writer.writerow(columns)
                yield buffer.getvalue()

                buffer.seek(0)
                buffer.truncate(0)

                while True:
                    rows = cursor.fetchmany(500)

                    if not rows:
                        break

                    writer.writerows(rows)
                    yield buffer.getvalue()

                    buffer.seek(0)
                    buffer.truncate(0)

            else:
                encoder = json.JSONEncoder(
                    ensure_ascii=False,
                    default=lambda value: (
                        value.hex()
                        if isinstance(value, bytes)
                        else str(value)
                    )
                )

                yield "["

                first_row = True

                while True:
                    rows = cursor.fetchmany(500)

                    if not rows:
                        break

                    for row in rows:
                        record = dict(zip(columns, row))

                        if not first_row:
                            yield ","

                        yield encoder.encode(record)
                        first_row = False

                yield "]"

        finally:
            cursor.close()
            connection.close()

    filename = f"{database_name}_{table_name}.{export_format}"

    media_type = (
        "text/csv; charset=utf-8"
        if export_format == "csv"
        else "application/json"
    )

    return generate(), filename, media_type
