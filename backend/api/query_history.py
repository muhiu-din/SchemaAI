
from fastapi import APIRouter, HTTPException, Query

from backend.services.query_history_service import (
    get_query_history,
    delete_query_history,
    clear_query_history
)


router = APIRouter(
    prefix="/api/query-history",
    tags=["Query History"]
)


@router.get("/")
def list_query_history(
    database_name: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0)
):
    try:
        history = get_query_history(
            database_name=database_name,
            limit=limit,
            offset=offset
        )

        return {
            "success": True,
            "count": len(history),
            "history": history
        }

    except Exception as error:
        print(f"Query history retrieval error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve query history."
        )


@router.delete("/{history_id}")
def delete_history_record(history_id: int):
    try:
        deleted = delete_query_history(history_id)

        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="Query history record not found."
            )

        return {
            "success": True,
            "deleted_id": history_id,
            "message": "Query history record deleted."
        }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Query history deletion error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to delete query history record."
        )


@router.delete("/")
def clear_history(
    database_name: str | None = None,
    confirm: bool = Query(default=False)
):
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to clear query history."
        )

    try:
        deleted_count = clear_query_history(database_name)

        return {
            "success": True,
            "deleted_count": deleted_count,
            "message": "Query history cleared successfully."
        }

    except Exception as error:
        print(f"Query history clearing error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to clear query history."
        )
