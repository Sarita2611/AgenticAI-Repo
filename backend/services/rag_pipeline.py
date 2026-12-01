import hashlib
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlparse

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_postgres import Column, PGEngine, PGVectorStore
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

from app.database import DATABASE_URL, engine as database_engine

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = (
    BACKEND_ROOT.parent if (BACKEND_ROOT.parent / "docs").is_dir() else BACKEND_ROOT
)
DEFAULT_DOCUMENT_PATH = REPOSITORY_ROOT / "docs" / "Input-document"
RAG_CHUNK_SIZE = 1000
RAG_CHUNK_OVERLAP = 200
RAG_TOP_K = 4
RAG_EMBEDDING_DIMENSIONS = 1536
RAG_VECTOR_TABLE = "hr_policy_embeddings"
RAG_EMBEDDING_MODEL = "text-embedding-3-small"


class RagPipelineError(RuntimeError):
    pass


def resolve_document_path(configured_path: str | None) -> Path:
    if not configured_path:
        return DEFAULT_DOCUMENT_PATH

    parsed = urlparse(configured_path)
    if parsed.scheme != "file":
        path = Path(configured_path)
        return path if path.is_absolute() else REPOSITORY_ROOT / path

    path = unquote(parsed.path)
    if (
        os.name == "nt"
        and path.startswith("/")
        and len(path) > 2
        and path[2] == ":"
    ):
        path = path[1:]
    resolved_path = Path(path)
    return (
        resolved_path
        if resolved_path.is_absolute()
        else REPOSITORY_ROOT / resolved_path
    )


def extract_document(document_path: Path) -> list[Document]:
    if document_path.is_dir():
        pdf_paths = sorted(
            path
            for path in document_path.iterdir()
            if path.is_file() and path.suffix.casefold() == ".pdf"
        )
        if not pdf_paths:
            raise RagPipelineError(
                "The configured input directory contains no PDF documents."
            )
    elif document_path.is_file():
        pdf_paths = [document_path]
    else:
        raise RagPipelineError("The configured RAG document path could not be found.")

    documents = []
    for pdf_path in pdf_paths:
        loaded_pages = PyPDFLoader(str(pdf_path)).load()
        if not loaded_pages:
            raise RagPipelineError(
                f"The PDF document {pdf_path.name} contains no pages."
            )
        for page in loaded_pages:
            page.metadata["source_file"] = pdf_path.name
        documents.extend(loaded_pages)
    if not documents:
        raise RagPipelineError("The configured PDF documents contain no pages.")
    return documents


def chunk_documents(documents: list[Document]) -> tuple[Document, ...]:
    chunks = RecursiveCharacterTextSplitter(
        chunk_size=RAG_CHUNK_SIZE,
        chunk_overlap=RAG_CHUNK_OVERLAP,
    ).split_documents(documents)
    if not chunks:
        raise RagPipelineError("The configured HR policy PDF contains no text.")

    for chunk in chunks:
        page = chunk.metadata.get("page", 0)
        page_number = page + 1 if isinstance(page, int) else 1
        source_file = chunk.metadata.get("source_file")
        if not isinstance(source_file, str):
            source_file = "policy-document.pdf"
        chunk_hash = hashlib.sha256(
            f"{source_file}\0{page_number}\0{chunk.page_content}".encode("utf-8")
        ).hexdigest()[:16]
        chunk.metadata["chunk_id"] = (
            f"hr-policy-{Path(source_file).stem}-p{page_number}-{chunk_hash}"
        )
    return tuple(chunks)


@lru_cache(maxsize=1)
def _load_rag_chunks() -> tuple[Document, ...]:
    document_path = resolve_document_path(os.getenv("RAG_DOCUMENT_PATH"))
    return chunk_documents(extract_document(document_path))


def get_rag_chunks() -> list[Document]:
    return list(_load_rag_chunks())


def get_rag_configuration() -> dict[str, str | int]:
    return {
        "embedding_model": RAG_EMBEDDING_MODEL,
        "chunk_size": RAG_CHUNK_SIZE,
        "top_k": RAG_TOP_K,
    }


def _get_pg_vector_store(chunks: tuple[Document, ...]) -> PGVectorStore:
    pg_url = make_url(DATABASE_URL).set(drivername="postgresql+asyncpg")
    pg_engine = PGEngine.from_connection_string(
        url=pg_url.render_as_string(hide_password=False)
    )
    if not inspect(database_engine).has_table(RAG_VECTOR_TABLE):
        pg_engine.init_vectorstore_table(
            table_name=RAG_VECTOR_TABLE,
            vector_size=RAG_EMBEDDING_DIMENSIONS,
            id_column=Column("chunk_id", "TEXT", nullable=False),
        )

    vectorstore = PGVectorStore.create_sync(
        engine=pg_engine,
        table_name=RAG_VECTOR_TABLE,
        embedding_service=OpenAIEmbeddings(model=RAG_EMBEDDING_MODEL),
        id_column="chunk_id",
    )
    documents_by_id = {chunk.metadata["chunk_id"]: chunk for chunk in chunks}
    with database_engine.connect() as connection:
        stored_documents = {
            row.chunk_id: row.content
            for row in connection.execute(
                text(f'SELECT "chunk_id", "content" FROM "{RAG_VECTOR_TABLE}"')
            )
        }

    stale_ids = stored_documents.keys() - documents_by_id.keys()
    if stale_ids:
        vectorstore.delete(ids=list(stale_ids))

    changed_documents = [
        document
        for chunk_id, document in documents_by_id.items()
        if stored_documents.get(chunk_id) != document.page_content
    ]
    if changed_documents:
        vectorstore.add_documents(
            documents=changed_documents,
            ids=[document.metadata["chunk_id"] for document in changed_documents],
        )
    return vectorstore


@lru_cache(maxsize=1)
def get_rag_retriever() -> BaseRetriever:
    vectorstore = _get_pg_vector_store(_load_rag_chunks())
    return vectorstore.as_retriever(search_kwargs={"k": RAG_TOP_K})
