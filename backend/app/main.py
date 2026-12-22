
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.databases import router as database_router
from backend.api.table_management import router as table_management_router
from backend.api.exports import router as export_router
from backend.api.imports import router as import_router
from backend.api.queries import router as query_router
from backend.api.query_history import router as query_history_router
from backend.api.schema import router as schema_router
from backend.api.ai_queries import router as ai_query_router
from backend.api.chat import router as chat_router


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATABASE_DIR = PROJECT_ROOT / "databases"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)


app = FastAPI(
    title="SchemaAI API",
    description="AI-powered Database Management Platform",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register existing routers.
app.include_router(database_router)
app.include_router(table_management_router)
app.include_router(export_router)
app.include_router(import_router)
app.include_router(query_router)
app.include_router(query_history_router)
app.include_router(schema_router)
app.include_router(ai_query_router)

# New conversational AI router.
app.include_router(chat_router)


@app.get("/api/health")
def health_check():

    return {
        "status": "healthy",
        "application": "SchemaAI",
        "version": "1.0.0"
    }


@app.get("/api/databases")
def list_databases():

    databases = []

    for database_file in DATABASE_DIR.glob("*.db"):

        if database_file.is_file():

            databases.append({
                "name": database_file.name,
                "size_bytes": database_file.stat().st_size
            })

    return {
        "total": len(databases),
        "databases": databases
    }


@app.get("/")
def root():

    return {
        "message": "Welcome to SchemaAI",
        "status": "running",
        "documentation": "/docs"
    }
