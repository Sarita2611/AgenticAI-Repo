# HR Assistant API

## Setup

From the repository root, start PostgreSQL with `docker compose up -d db`.
Then from this directory, create `.env` from the example if needed, set
`OPENAI_API_KEY`, create a virtual environment, install requirements, and start
the app:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The database URL defaults to the Compose service on `localhost:4134`. The API
documentation is at `http://127.0.0.1:8000/docs`.

The chat service uses RAG over the PDF files in `docs/Input-document` by
default. Set `RAG_DOCUMENT_PATH` in `backend/.env` to a repository-relative or
absolute path to use a different PDF or directory. The service stores
embeddings in PostgreSQL using the pgvector extension. Docker Compose uses a
pgvector-enabled PostgreSQL image, enables the extension on startup, and mounts
the configured input-document folder. Chunks are synchronized by stable ID,
so existing embeddings persist across backend restarts and unchanged chunks
aren't re-embedded. Replies cite the source PDF and page numbers.
The assistant answers from the documents when they clearly support an answer.
Otherwise, it uses a separate LLM prompt for a general answer and identifies it
as general information rather than employer policy. If a user challenges an
answer, the assistant asks them to select a source PDF, page, and exact quote.
It verifies that quote against the page before asking the LLM to review and
correct the response using that evidence.

The customer portal runs at `http://localhost:5173`; the admin console runs
separately at `http://localhost:5174`.

The chatbot endpoints require a configured OpenAI API key. The demo user
endpoints do not implement authentication.

Run backend tests with `python -m pytest`.
