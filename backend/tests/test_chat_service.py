from pathlib import Path

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

from services import chat_service, rag_pipeline


def test_resolve_document_path_accepts_file_uri(tmp_path: Path):
    document = tmp_path / "remote-work-policy.pdf"
    document.touch()

    assert rag_pipeline.resolve_document_path(document.as_uri()) == document


def test_relative_document_path_resolves_from_repository_root():
    assert rag_pipeline.resolve_document_path("docs/Input-document") == (
        rag_pipeline.REPOSITORY_ROOT / "docs" / "Input-document"
    )


def test_extract_document_loads_all_pdfs_from_directory(monkeypatch, tmp_path: Path):
    for filename in ("remote-work-policy.pdf", "pto-and-leave-policy.pdf"):
        (tmp_path / filename).touch()

    class FakeLoader:
        def __init__(self, path):
            self.path = Path(path)

        def load(self):
            return [
                Document(
                    page_content=self.path.stem,
                    metadata={"page": 0},
                )
            ]

    monkeypatch.setattr(rag_pipeline, "PyPDFLoader", FakeLoader)

    documents = rag_pipeline.extract_document(tmp_path)

    assert {
        document.metadata["source_file"] for document in documents
    } == {"remote-work-policy.pdf", "pto-and-leave-policy.pdf"}


def test_chunk_documents_assigns_stable_page_aware_ids(monkeypatch):
    class FakeSplitter:
        def __init__(self, **kwargs):
            assert kwargs == {
                "chunk_size": rag_pipeline.RAG_CHUNK_SIZE,
                "chunk_overlap": rag_pipeline.RAG_CHUNK_OVERLAP,
            }

        def split_documents(self, documents):
            return [
                Document(
                    page_content="Annual leave allowance is 20 days.",
                    metadata={"page": 6, "source_file": "pto-and-leave-policy.pdf"},
                )
            ]

    monkeypatch.setattr(rag_pipeline, "RecursiveCharacterTextSplitter", FakeSplitter)
    source = [Document(page_content="Policy source", metadata={"page": 6})]

    first = rag_pipeline.chunk_documents(source)
    second = rag_pipeline.chunk_documents(source)

    assert first[0].metadata["chunk_id"].startswith(
        "hr-policy-pto-and-leave-policy-p7-"
    )
    assert first[0].metadata["chunk_id"] == second[0].metadata["chunk_id"]


def test_generate_reply_passes_latest_question_and_history(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    received = {}

    def fake_answer(question, history, system_prompt):
        received.update(
            question=question,
            history=history,
            system_prompt=system_prompt,
        )
        return "The policy answer.", [
            Document(
                page_content="Policy answer",
                metadata={
                    "page": 1,
                    "source_file": "remote-work-policy.pdf",
                },
            ),
            Document(
                page_content="More policy",
                metadata={
                    "page": 4,
                    "source_file": "pto-and-leave-policy.pdf",
                },
            ),
        ]

    monkeypatch.setattr(chat_service, "answer_from_manual", fake_answer)

    reply = chat_service.generate_reply(
        [
            {"role": "system", "content": "HR system instructions"},
            {"role": "user", "content": "Earlier question"},
            {"role": "assistant", "content": "Earlier answer"},
            {"role": "user", "content": "Current question"},
        ]
    )

    assert reply == (
        "The policy answer.\n\n"
        "Sources: remote-work-policy.pdf (pages: 2); "
        "pto-and-leave-policy.pdf (pages: 5)"
    )
    assert received == {
        "question": "Current question",
        "history": "user: Earlier question\nassistant: Earlier answer",
        "system_prompt": "HR system instructions",
    }


def test_generate_reply_refuses_when_no_document_pages_are_retrieved(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    monkeypatch.setattr(
        chat_service,
        "answer_from_manual",
        lambda question, history, system_prompt: (
            chat_service.REFUSAL_RESPONSE,
            [],
        ),
    )

    reply = chat_service.generate_reply(
        [{"role": "user", "content": "What is the policy?"}]
    )

    assert reply == (
        f"{chat_service.REFUSAL_RESPONSE}\n\n{chat_service.WEB_SEARCH_OFFER}"
    )


def test_yes_confirmation_searches_the_question_that_was_refused(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    searched = []
    monkeypatch.setattr(
        chat_service,
        "_search_web",
        lambda question: searched.append(question) or "General web answer.",
    )

    reply = chat_service.generate_reply(
        [
            {"role": "system", "content": "HR system instructions"},
            {"role": "user", "content": "What is the general notice period?"},
            {
                "role": "assistant",
                "content": (
                    f"{chat_service.REFUSAL_RESPONSE}\n\n"
                    f"{chat_service.WEB_SEARCH_OFFER}"
                ),
            },
            {"role": "user", "content": "Yes"},
        ]
    )

    assert reply == "General web answer."
    assert searched == ["What is the general notice period?"]


def test_no_confirmation_does_not_search_or_require_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        chat_service,
        "_search_web",
        lambda question: (_ for _ in ()).throw(
            AssertionError("Search should not run after No.")
        ),
    )

    reply = chat_service.generate_reply(
        [
            {"role": "user", "content": "What is the general notice period?"},
            {
                "role": "assistant",
                "content": (
                    f"{chat_service.REFUSAL_RESPONSE}\n\n"
                    f"{chat_service.WEB_SEARCH_OFFER}"
                ),
            },
            {"role": "user", "content": "No"},
        ]
    )

    assert reply == "Understood. I won't search the web."


def test_web_search_summarizes_and_lists_only_http_sources(monkeypatch):
    captured_prompt = {}

    class FakeDDGS:
        def __enter__(self):
            return self

        def __exit__(self, exception_type, exception, traceback):
            return False

        def text(self, query, max_results):
            assert query == "employee notice period"
            assert max_results == 5
            return [
                {
                    "title": "Employment guide",
                    "body": "General guidance on notice periods.",
                    "href": "https://example.com/guide",
                },
                {
                    "title": "Invalid result",
                    "body": "Do not include this URL.",
                    "href": "javascript:alert(1)",
                },
            ]

    def fake_llm(prompt):
        captured_prompt["text"] = prompt.to_string()
        return "General web information: notice periods vary."

    monkeypatch.setattr(chat_service, "DDGS", FakeDDGS)
    monkeypatch.setattr(
        chat_service,
        "ChatOpenAI",
        lambda **kwargs: RunnableLambda(fake_llm),
    )

    reply = chat_service._search_web("employee notice period")

    assert reply.endswith(
        "Web search sources:\n- Employment guide: https://example.com/guide"
    )
    assert "General guidance on notice periods." in captured_prompt["text"]
    assert "javascript:alert(1)" not in reply


def test_rag_chain_uses_retrieved_document_context(monkeypatch):
    captured_prompt = {}
    chunks = [
        Document(
            page_content="Annual leave allowance is 20 days.",
            metadata={
                "page": 6,
                "chunk_id": "hr-policy-p7-test",
                "source_file": "pto-and-leave-policy.pdf",
            },
        )
    ]

    class FakeVectorStore:
        def as_retriever(self, **kwargs):
            assert kwargs == {"search_kwargs": {"k": rag_pipeline.RAG_TOP_K}}
            return RunnableLambda(lambda question: chunks)

    def fake_llm(prompt):
        captured_prompt["text"] = prompt.to_string()
        return "The policy answer."

    monkeypatch.setattr(chat_service, "get_rag_chunks", lambda: chunks)
    monkeypatch.setattr(
        chat_service,
        "get_rag_retriever",
        lambda: FakeVectorStore().as_retriever(
            search_kwargs={"k": rag_pipeline.RAG_TOP_K}
        ),
    )
    monkeypatch.setattr(
        chat_service,
        "ChatOpenAI",
        lambda **kwargs: RunnableLambda(fake_llm),
    )
    chat_service._get_rag_pipeline.cache_clear()

    try:
        retriever, answer_chain, chunks = chat_service._get_rag_pipeline()
        documents = retriever.invoke("How much annual leave is available?")
        reply = answer_chain.invoke(
            {
                "question": "How much annual leave is available?",
                "history": "",
                "system_prompt": "You are an HR assistant.",
                "context": chat_service.format_docs(documents),
            }
        )
    finally:
        chat_service._get_rag_pipeline.cache_clear()

    assert reply == "The policy answer."
    assert (
        "pto-and-leave-policy.pdf, page 7:\n"
        "Annual leave allowance is 20 days."
    ) in captured_prompt["text"]
    assert chunks[0].metadata["chunk_id"] == "hr-policy-p7-test"
    assert "Do not use outside knowledge" in " ".join(
        captured_prompt["text"].split()
    )
    assert chat_service.REFUSAL_RESPONSE in captured_prompt["text"]
