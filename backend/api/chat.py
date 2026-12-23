
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from conversation import ask_model

from backend.services.database_service import get_database_schema

from backend.services.chat_session_service import (
    create_chat_session,
    get_chat_session,
    get_chat_messages,
    list_chat_sessions,
    save_chat_messages,
    delete_chat_session
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/chat",
    tags=["Chat"]
)


class CreateChatSessionRequest(BaseModel):
    database_name: str = Field(
        min_length=1,
        max_length=128
    )


class ChatMessageRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=5000
    )


@router.post("/sessions", status_code=201)
def create_session(request: CreateChatSessionRequest):

    database_name = request.database_name.strip()

    if not database_name:
        raise HTTPException(
            status_code=422,
            detail="Database name cannot be empty."
        )

    # Validate that the selected database exists.
    try:
        get_database_schema(database_name)

    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Database not found."
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    session = create_chat_session(database_name)

    return {
        "success": True,
        "message": "Chat session created successfully.",
        "session": session
    }


@router.get("/sessions")
def list_sessions(database_name: str | None = None):
    return {
        "success": True,
        "sessions": list_chat_sessions(database_name)
    }


@router.post("/sessions/{session_id}/messages")
def send_message(
    session_id: str,
    request: ChatMessageRequest
):

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty."
        )

    session = get_chat_session(session_id)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Chat session not found."
        )

    database_name = session["database_name"]

    # Retrieve this session's conversation history.
    stored_messages = get_chat_messages(session_id)

    history = [
        {
            "role": message["role"],
            "content": message["content"]
        }
        for message in stored_messages
    ]

    previous_message_count = len(history)

    try:

        # Run the existing conversational agent.
        answer = ask_model(
            question=question,
            database_name=database_name,
            history=history
        )

        # Only save messages added by this interaction.
        new_messages = history[previous_message_count:]

        save_chat_messages(
            session_id=session_id,
            messages=new_messages
        )

        return {
            "success": True,
            "session_id": session_id,
            "database_name": database_name,
            "question": question,
            "answer": answer
        }

    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="The database associated with this session no longer exists."
        )

    except Exception as error:
        # Request shape/length validation is handled by FastAPI before entering
        # this function. Errors here are from model, SQL, or persistence work.
        logger.exception("Chat message processing failed for session %s", session_id)

        raise HTTPException(
            status_code=500,
            detail=f"Failed to process the chat message: {error}"
        )


@router.get("/sessions/{session_id}")
def get_session(session_id: str):

    session = get_chat_session(session_id)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Chat session not found."
        )

    messages = get_chat_messages(session_id)

    return {
        "success": True,
        "session": session,
        "messages": messages
    }


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str):

    deleted = delete_chat_session(session_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Chat session not found."
        )

    return {
        "success": True,
        "message": "Chat session deleted successfully.",
        "session_id": session_id
    }
