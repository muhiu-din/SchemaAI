
from fastapi import APIRouter, HTTPException

from backend.services.table_service import rename_table

router = APIRouter(
    prefix="/api/databases",
    tags=["Table Management"]
)


@router.put("/{database_name}/tables/{table_name}/rename")
def rename_existing_table(
    database_name: str,
    table_name: str,
    new_name: str
):
    try:
        return rename_table(
            database_name,
            table_name,
            new_name
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        print(f"Table rename error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to rename table."
        )
