
import sqlite3
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.database_service import get_database_path
from backend.services.query_history_service import save_query_history
from query_executor import execute_query


router = APIRouter(
    prefix="/api/databases",
    tags=["SQL Queries"]
)


class QueryRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=50_000)
    parameters: list | dict = Field(default_factory=list)


@router.post("/{database_name}/query")
def execute_database_query(
    database_name: str,
    request: QueryRequest
):
    database_path = get_database_path(database_name)

    if not database_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Database '{database_name}' does not exist."
        )

    start_time = time.perf_counter()

    try:
        result = execute_query(
            sql=request.sql,
            parameters=request.parameters,
            database_path=str(database_path)
        )

        execution_time = (
            time.perf_counter() - start_time
        ) * 1000

        save_query_history(
            database_name=database_name,
            query=request.sql,
            status="success",
            row_count=len(result["rows"]),
            execution_time_ms=round(execution_time, 2)
        )

        return {
            "success": True,
            "database": database_name,
            "query": request.sql,
            "columns": result["columns"],
            "rows": result["rows"],
            "row_count": len(result["rows"]),
            "truncated": result["truncated"],
            "execution_time_ms": round(execution_time, 2)
        }

    except ValueError as error:
        execution_time = (
            time.perf_counter() - start_time
        ) * 1000

        save_query_history(
            database_name=database_name,
            query=request.sql,
            status="failed",
            execution_time_ms=round(execution_time, 2),
            error_message=str(error)
        )

        raise HTTPException(status_code=400, detail=str(error))

    except sqlite3.Error as error:
        execution_time = (
            time.perf_counter() - start_time
        ) * 1000

        save_query_history(
            database_name=database_name,
            query=request.sql,
            status="failed",
            execution_time_ms=round(execution_time, 2),
            error_message=str(error)
        )

        raise HTTPException(
            status_code=400,
            detail=f"SQL execution failed: {error}"
        )

    except Exception as error:
        execution_time = (
            time.perf_counter() - start_time
        ) * 1000

        try:
            save_query_history(
                database_name=database_name,
                query=request.sql,
                status="failed",
                execution_time_ms=round(execution_time, 2),
                error_message="Unexpected query execution error."
            )
        except Exception as history_error:
            print(f"Could not save query history: {history_error}")

        print(f"Query execution error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while executing the query."
        )
