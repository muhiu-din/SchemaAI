
from fastapi import APIRouter, HTTPException

from backend.services.database_service import get_database_schema


router = APIRouter(
    prefix="/api/databases",
    tags=["Database Schema"]
)


@router.get("/{database_name}/schema")
def retrieve_database_schema(database_name: str):
    try:
        return {
            "success": True,
            **get_database_schema(database_name)
        }

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        print(f"Schema retrieval error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve database schema."
        )
