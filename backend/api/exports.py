
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.services.export_service import export_table_data

router = APIRouter(
    prefix="/api/databases",
    tags=["Data Export"]
)


@router.get("/{database_name}/tables/{table_name}/export")
def export_existing_table(
    database_name: str,
    table_name: str,
    format: str = Query(default="csv", pattern="^(csv|json)$")
):
    try:
        content, filename, media_type = export_table_data(
            database_name=database_name,
            table_name=table_name,
            export_format=format
        )

        return StreamingResponse(
            content,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        print(f"Table export error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to export table data."
        )
