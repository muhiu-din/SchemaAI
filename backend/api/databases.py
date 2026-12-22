
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from backend.services.database_service import delete_database
import sqlite3
from backend.services.database_service import backup_database
from backend.services.database_service import restore_database
from backend.services.database_service import (
    list_databases,
    create_database,
    connect_database,
    create_table,
    delete_table,
    add_column,
    rename_column,
    inspect_table_schema,
    change_column_type
)

from backend.services.column_service import delete_column


router = APIRouter(
    prefix="/api/databases",
    tags=["Databases"]
)

class RestoreDatabaseRequest(BaseModel):
    backup_database: str
    confirm_overwrite: bool = False

class CreateDatabaseRequest(BaseModel):
    name: str
    database_schema: dict = Field(alias="schema")


@router.get("/")
def get_databases():
    databases = list_databases()

    return {
        "total": len(databases),
        "databases": databases
    }


@router.post("/")
def create_new_database(request: CreateDatabaseRequest):
    try:
        return create_database(
            request.name,
            request.database_schema
        )

    except (ValueError, FileExistsError) as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        print("Database creation error:", error)

        raise HTTPException(
            status_code=500,
            detail="An internal error occurred while creating the database."
        )


@router.get("/{database_name}")
def inspect_database(database_name: str):
    try:
        connection = connect_database(
            database_name,
            read_only=True
        )

        try:
            tables = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name NOT LIKE 'sqlite_%'
                ORDER BY name
                """
            ).fetchall()

            result = []

            for table in tables:
                table_name = table[0]
                quoted_table = '"' + table_name.replace('"', '""') + '"'

                columns = connection.execute(
                    f"PRAGMA table_info({quoted_table})"
                ).fetchall()

                row_count = connection.execute(
                    f"SELECT COUNT(*) FROM {quoted_table}"
                ).fetchone()[0]

                result.append({
                    "name": table_name,
                    "columns": [
                        {
                            "name": column[1],
                            "type": column[2],
                            "primary_key": bool(column[5])
                        }
                        for column in columns
                    ],
                    "row_count": row_count
                })

            return {
                "database": database_name,
                "total_tables": len(result),
                "tables": result
            }

        finally:
            connection.close()

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/{database_name}/tables/{table_name}/rows")
def get_table_rows(
    database_name: str,
    table_name: str,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0)
):
    try:
        connection = connect_database(database_name, read_only=True)

        try:
            table = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name = ?
                """,
                (table_name,)
            ).fetchone()

            if table is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Table '{table_name}' not found."
                )

            quoted_table = '"' + table_name.replace('"', '""') + '"'

            total_rows = connection.execute(
                f"SELECT COUNT(*) FROM {quoted_table}"
            ).fetchone()[0]

            rows = connection.execute(
                f"SELECT * FROM {quoted_table} LIMIT ? OFFSET ?",
                (limit, offset)
            ).fetchall()

            columns = [
                column[1]
                for column in connection.execute(
                    f"PRAGMA table_info({quoted_table})"
                ).fetchall()
            ]

            return {
                "database": database_name,
                "table": table_name,
                "columns": columns,
                "total_rows": total_rows,
                "limit": limit,
                "offset": offset,
                "rows_returned": len(rows),
                "rows": [list(row) for row in rows]
            }

        finally:
            connection.close()

    except HTTPException:
        raise

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve table records."
        )


@router.post("/{database_name}/tables/{table_name}/rows")
def insert_table_row(
    database_name: str,
    table_name: str,
    row: dict
):
    if not isinstance(row, dict) or not row:
        raise HTTPException(
            status_code=400,
            detail="Request body must contain at least one column and value."
        )

    try:
        connection = connect_database(database_name, read_only=False)

        try:
            table = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name = ?
                """,
                (table_name,)
            ).fetchone()

            if table is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Table '{table_name}' not found."
                )

            quoted_table = '"' + table_name.replace('"', '""') + '"'

            table_info = connection.execute(
                f"PRAGMA table_info({quoted_table})"
            ).fetchall()

            valid_columns = {column[1] for column in table_info}

            unknown_columns = set(row.keys()) - valid_columns

            if unknown_columns:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown columns: {sorted(unknown_columns)}"
                )

            column_names = list(row.keys())

            quoted_columns = [
                '"' + name.replace('"', '""') + '"'
                for name in column_names
            ]

            placeholders = ", ".join(["?"] * len(column_names))

            sql = (
                f"INSERT INTO {quoted_table} "
                f"({', '.join(quoted_columns)}) "
                f"VALUES ({placeholders})"
            )

            values = [row[column] for column in column_names]

            cursor = connection.execute(sql, values)
            connection.commit()

            inserted_record = connection.execute(
                f"SELECT * FROM {quoted_table} WHERE rowid = ?",
                (cursor.lastrowid,)
            ).fetchone()

            columns = [column[1] for column in table_info]

            return {
                "success": True,
                "database": database_name,
                "table": table_name,
                "inserted_id": cursor.lastrowid,
                "record": dict(zip(columns, inserted_record))
            }

        finally:
            connection.close()

    except HTTPException:
        raise

    except sqlite3.IntegrityError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Database constraint violation: {error}"
        )

    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid record data.")

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to insert record.")


@router.put("/{database_name}/tables/{table_name}/rows/{record_id}")
def update_table_row(
    database_name: str,
    table_name: str,
    record_id: str,
    updates: dict
):
    if not isinstance(updates, dict) or not updates:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one field to update."
        )

    try:
        connection = connect_database(database_name, read_only=False)

        try:
            table = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name = ?
                """,
                (table_name,)
            ).fetchone()

            if table is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Table '{table_name}' not found."
                )

            quoted_table = '"' + table_name.replace('"', '""') + '"'

            table_info = connection.execute(
                f"PRAGMA table_info({quoted_table})"
            ).fetchall()

            valid_columns = {column[1] for column in table_info}

            primary_keys = [
                column[1]
                for column in table_info
                if column[5] > 0
            ]

            if len(primary_keys) != 1:
                raise HTTPException(
                    status_code=400,
                    detail="This operation requires a single-column primary key."
                )

            primary_key = primary_keys[0]

            unknown_columns = set(updates.keys()) - valid_columns

            if unknown_columns:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown columns: {sorted(unknown_columns)}"
                )

            if primary_key in updates:
                raise HTTPException(
                    status_code=400,
                    detail="Updating the primary key is not allowed."
                )

            quoted_pk = '"' + primary_key.replace('"', '""') + '"'

            set_clauses = [
                '"' + column.replace('"', '""') + '" = ?'
                for column in updates
            ]

            values = list(updates.values())

            sql = (
                f"UPDATE {quoted_table} "
                f"SET {', '.join(set_clauses)} "
                f"WHERE {quoted_pk} = ?"
            )

            values.append(record_id)

            cursor = connection.execute(sql, values)

            if cursor.rowcount == 0:
                raise HTTPException(
                    status_code=404,
                    detail=f"Record with {primary_key}={record_id} not found."
                )

            connection.commit()

            updated_record = connection.execute(
                f"SELECT * FROM {quoted_table} WHERE {quoted_pk} = ?",
                (record_id,)
            ).fetchone()

            columns = [column[1] for column in table_info]

            return {
                "success": True,
                "database": database_name,
                "table": table_name,
                "updated_record": dict(zip(columns, updated_record))
            }

        finally:
            connection.close()

    except HTTPException:
        raise

    except sqlite3.IntegrityError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Database constraint violation: {error}"
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid update data.")

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to update record.")


@router.delete("/{database_name}/tables/{table_name}/rows/{record_id}")
def delete_table_row(
    database_name: str,
    table_name: str,
    record_id: str
):
    try:
        connection = connect_database(database_name, read_only=False)

        try:
            table = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name = ?
                """,
                (table_name,)
            ).fetchone()

            if table is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Table '{table_name}' not found."
                )

            quoted_table = '"' + table_name.replace('"', '""') + '"'

            table_info = connection.execute(
                f"PRAGMA table_info({quoted_table})"
            ).fetchall()

            primary_keys = [
                column[1]
                for column in table_info
                if column[5] > 0
            ]

            if len(primary_keys) != 1:
                raise HTTPException(
                    status_code=400,
                    detail="This operation requires a single-column primary key."
                )

            primary_key = primary_keys[0]
            quoted_pk = '"' + primary_key.replace('"', '""') + '"'

            cursor = connection.execute(
                f"DELETE FROM {quoted_table} WHERE {quoted_pk} = ?",
                (record_id,)
            )

            if cursor.rowcount == 0:
                raise HTTPException(
                    status_code=404,
                    detail=f"Record with {primary_key}={record_id} not found."
                )

            connection.commit()

            return {
                "success": True,
                "database": database_name,
                "table": table_name,
                "deleted_id": record_id,
                "message": "Record deleted successfully."
            }

        finally:
            connection.close()

    except HTTPException:
        raise

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this record because other records reference it."
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid request.")

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to delete record.")


@router.post("/{database_name}/tables")
def create_new_table(database_name: str, table: dict):
    try:
        return create_table(database_name, table)

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except (ValueError, FileExistsError) as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to create table.")


@router.delete("/{database_name}/tables/{table_name}")
def delete_existing_table(
    database_name: str,
    table_name: str,
    confirm: bool = Query(default=False)
):
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to permanently delete this table."
        )

    try:
        return delete_table(database_name, table_name)

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to delete table.")


@router.post("/{database_name}/tables/{table_name}/columns")
def add_new_column(
    database_name: str,
    table_name: str,
    column: dict
):
    try:
        return add_column(database_name, table_name, column)

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to add column.")


@router.put("/{database_name}/tables/{table_name}/columns/{column_name}")
def rename_existing_column(
    database_name: str,
    table_name: str,
    column_name: str,
    new_name: str
):
    try:
        return rename_column(
            database_name,
            table_name,
            column_name,
            new_name
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to rename column.")


@router.get("/{database_name}/tables/{table_name}/schema")
def get_table_schema(database_name: str, table_name: str):
    try:
        return inspect_table_schema(database_name, table_name)

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except Exception:
        raise HTTPException(status_code=500, detail="Unable to inspect table schema.")


@router.put("/{database_name}/tables/{table_name}/columns/{column_name}/type")
def change_existing_column_type(
    database_name: str,
    table_name: str,
    column_name: str,
    new_data_type: str
):
    try:
        return change_column_type(
            database_name,
            table_name,
            column_name,
            new_data_type
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to change column data type."
        )


@router.delete(
    "/{database_name}/tables/{table_name}/columns/{column_name}"
)
def delete_existing_column(
    database_name: str,
    table_name: str,
    column_name: str,
    confirm: bool = Query(default=False)
):
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to permanently delete this column."
        )

    try:
        return delete_column(
            database_name,
            table_name,
            column_name
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        print("Column deletion error:", error)

        raise HTTPException(
            status_code=500,
            detail="Unable to delete column."
        )


@router.delete("/{database_name}")
def delete_existing_database(
    database_name: str,
    confirm: bool = Query(default=False)
):
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to permanently delete this database."
        )

    try:
        return delete_database(database_name)

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))

    except Exception as error:
        print(f"Database deletion error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to delete database."
        )


@router.post("/{database_name}/backup")
def create_database_backup(database_name: str):
    try:
        return backup_database(database_name)

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        print(f"Database backup error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to create database backup."
        )


@router.post("/{database_name}/restore")
def restore_existing_database(
    database_name: str,
    request: RestoreDatabaseRequest
):
    try:
        return restore_database(
            backup_database_name=request.backup_database,
            target_database_name=database_name,
            confirm_overwrite=request.confirm_overwrite
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))

    except Exception as error:
        print(f"Database restore error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to restore database."
        )
