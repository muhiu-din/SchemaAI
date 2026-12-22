
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from text_to_sql import ask_database


router = APIRouter(
    prefix="/api/databases",
    tags=["AI Database Queries"]
)


class AIQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=5000)


@router.post("/{database_name}/ask")
def ask_ai_database(
    database_name: str,
    request: AIQueryRequest
):
    try:
        result = ask_database(
            question=request.question,
            database_name=database_name
        )

        return {
            "success": True,
            **result
        }

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        print(f"AI database query error: {error}")

        raise HTTPException(
            status_code=500,
            detail="AI query generation or execution failed."
        )
