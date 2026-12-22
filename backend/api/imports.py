
import sqlite3

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.services.import_service import import_table_csv


router = APIRouter(
    prefix="/api/databases",
    tags=["Data Import"]
)


@router.post("/{database_name}/tables/{table_name}/import")
async def import_existing_table(
    database_name: str,
    table_name: str,
    file: UploadFile = File(...)
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a CSV file."
        )

    try:
        content = await file.read(10 * 1024 * 1024 + 1)

        result = import_table_csv(
            database_name=database_name,
            table_name=table_name,
            csv_content=content
        )

        return result

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except sqlite3.IntegrityError as error:
        raise HTTPException(
            status_code=409,
            detail=f"Import failed due to a database constraint: {error}"
        )

    except Exception as error:
        print(f"CSV import error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to import CSV data."
        )

    finally:
        await file.close()
