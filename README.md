# SchemaAI

SchemaAI is a local database workspace with a Next.js frontend and a FastAPI backend. It includes a database explorer, a read-only SQL editor, and an AI chat that uses an Ollama model to answer database questions.

## Requirements

- Python 3.10 or newer
- Node.js and npm
- Ollama for AI chat features

## Setup

### Backend

From the project root, create and activate a virtual environment, then install the backend packages:

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install fastapi uvicorn python-multipart sqlglot ollama
```

Start the API from the project root so Python can resolve the project modules:

```bash
uvicorn backend.app.main:app --reload
```

The API runs at `http://127.0.0.1:8000`. Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

### Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. The frontend uses `http://127.0.0.1:8000` as its API URL by default. To change it, set `NEXT_PUBLIC_API_URL` in `frontend/.env.local`.

## AI chat

Install and start [Ollama](https://ollama.com/), then pull the model configured by `conversation.py`:

```bash
ollama pull qwen3:4b
```

The backend must be running for the chat page to create sessions, load history, and send messages. The database query pipeline permits read-only `SELECT` queries; the SQL editor and AI assistant do not execute database modifications.

## Data

Place SQLite database files in `databases/` for the API to discover them. The included database files can be used for local development. Chat sessions and SQL query history are stored under `backend/data/`.

## Frontend checks

```bash
cd frontend
npm run lint
npm run build
```
