# Architecture

## Components

- `backend/app/main.py` creates the FastAPI application, configures CORS, and
  initializes SQLModel tables when the API starts.
- `backend/api/` contains the HTTP routes for users, chat, heroes, greetings,
  learning topics, and RAG evaluation.
- `backend/models/schemas.py` defines SQLModel database tables and API schemas,
  including evaluation datasets, runs, and per-question results.
- `backend/app/database.py` creates the SQLAlchemy engine and request-scoped
  database sessions from `DATABASE_URL`.
- `backend/services/rag_pipeline.py` extracts PDF pages, chunks the content,
  embeds and synchronizes chunks in the persistent PostgreSQL pgvector store,
  and provides a retriever. The `RAG_DOCUMENT_PATH` setting accepts a PDF or a
  directory of PDFs.
- `backend/services/chat_service.py` orchestrates retrieval and answer
  generation, includes source filenames and page numbers with supported
  answers, and converts configuration or provider failures into explicit
  service errors.
- `frontend/customer-chatbot-hr-portal/` is the responsive React chatbot UI.
- `frontend/admin-panel/` is a username-gated demo console for user/hero CRUD,
  RAG evaluation, chat history, and direct Swagger access.

The API is the shared boundary for the frontends. The customer portal uses
username-only demo login; the admin starter has no authentication or
authorization and is not suitable for production.

## Request flows

1. The customer portal posts to `/users/` to create a demo user or
   `/users/login` to look one up.
2. The portal loads `/chat/history/{user_id}` and sends messages to `/chat/`.
3. The chat API checks the user, retrieves recent history, calls the chat
   service, and stores both sides of the exchange. On the first chat request,
   the service loads the PDFs configured by `RAG_DOCUMENT_PATH` and synchronizes
   their chunks with the persistent pgvector store, embedding only new or
   changed chunks.
   If retrieved context cannot answer, the service uses a separate general
   answer prompt and does not present that answer as employer policy.
   If a user challenges an answer, the service asks them to identify a PDF,
   page, and quote using the customer portal's document selector and evidence
   form. The service verifies the quote against the document, then asks the LLM
   to re-evaluate the answer using that evidence.
4. The admin console calls the user and hero CRUD endpoints and reads
   `/chat/history/{user_id}`. Its evaluation dashboard supports labeled
   dataset creation, run comparisons, and per-question retrieved-context
   inspection. Retrieval scores use relevant chunk IDs; answer scores are
   produced by an LLM judge. Swagger at `/docs` remains available for trying
   any other API operation.

## Configuration and runtime

Copy `backend/.env.example` to `backend/.env`, configure the database URL and
`OPENAI_API_KEY`, and set `RAG_DOCUMENT_PATH` to a PDF or a directory of PDFs.
It defaults to `docs/Input-document`. PostgreSQL is supplied by the root
`docker-compose.yml`; it exposes port `4134` on the host. The Vite development
servers use ports `5173` (customer) and `5174` (admin), both allowed by the
API's CORS configuration. Compose mounts `docs/Input-document` into the backend
container at the matching path.
