import re
import threading
import time
import zlib
from queue import Queue

import pytest
from langchain_core.messages import AIMessage, SystemMessage
from qdrant_client import QdrantClient

from moodle_ai_agent.agent.graph import build_agent
from moodle_ai_agent.agent.retriever import Retriever
from moodle_ai_agent.application.conversation_service import (
    ConversationNotFoundError,
    ConversationService,
)
from moodle_ai_agent.application.databases import (
    conversation_database,
    user_database,
)
from moodle_ai_agent.data_preparation import (
    file_processing_jobs_database as jobs_db,
)
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.workers.file_processing_worker import FileProcessingWorker
from moodle_ai_agent.workers.folder_watcher import FolderWatcher

VECTOR_SIZE = QdrantStore.VECTOR_SIZE

PHOTOSYNTHESIS_HTML = """
<html><body>
<h1>Photosynthesis</h1>
<p>Chloroplasts capture light energy and convert it into glucose.</p>
</body></html>
"""

ACIDS_HTML = """
<html><body>
<h1>Acids and bases</h1>
<p>An acid donates protons while a base accepts protons in titration.</p>
</body></html>
"""


class KeywordEmbeddings:
    """Deterministic bag-of-words embeddings, so retrieval needs no real model."""

    model_id = "test-keyword-model"

    def _embed(self, text):
        vector = [0.0] * VECTOR_SIZE

        for word in re.findall(r"[a-z]+", text.lower()):
            vector[zlib.crc32(word.encode()) % VECTOR_SIZE] += 1.0

        norm = sum(value * value for value in vector) ** 0.5 or 1.0

        return [value / norm for value in vector]

    def embed_documents(self, texts):
        return [self._embed(text) for text in texts]

    def embed_query(self, query):
        return self._embed(query)


class RecordingModel:
    def __init__(self):
        self.calls = []

    async def ainvoke(self, messages):
        self.calls.append(messages)
        return AIMessage(content="Answer based on [1].")

    def system_prompt(self, call_index=-1):
        return next(
            message.content
            for message in self.calls[call_index]
            if isinstance(message, SystemMessage)
        )


class BrokenRetriever:
    async def aretrieve(self, user_id, query):
        raise ConnectionError("Qdrant is down")


def wait_until_completed(expected_count, timeout=30):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        with jobs_db.get_db_connection() as conn:
            completed = conn.execute(
                "SELECT COUNT(*) FROM file_processing_jobs "
                "WHERE job_status = 'completed'"
            ).fetchone()[0]

        if completed == expected_count:
            return True

        time.sleep(0.1)

    return False


@pytest.fixture
def indexed_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs_db, "DB_PATH", tmp_path / "jobs.db")
    monkeypatch.setattr(user_database, "DB_PATH", tmp_path / "users.db")
    jobs_db.init_db()
    user_database.init_db()

    user_ids = [
        user_database.add_user(
            email=f"user{number}@example.com",
            app_password="app-password",
            moodle_login="login",
            moodle_pass="password",
            moodle_url="https://moodle.example.com",
        )
        for number in (1, 2)
    ]

    root_dir = tmp_path / "data"

    for user_id, course, filename, html in (
        (user_ids[0], "Biology", "photosynthesis.html", PHOTOSYNTHESIS_HTML),
        (user_ids[1], "Chemistry", "acids.html", ACIDS_HTML),
    ):
        course_dir = root_dir / str(user_id) / course
        course_dir.mkdir(parents=True)
        (course_dir / filename).write_text(html, encoding="utf-8")

    embedder = KeywordEmbeddings()
    qdrant_client = QdrantClient(":memory:")
    file_queue = Queue()

    worker = FileProcessingWorker(
        queue=file_queue,
        embedder=embedder,
        qdrant_client=qdrant_client,
    )
    worker_thread = threading.Thread(target=worker.run, daemon=True)
    worker_thread.start()

    # Files that existed before the app started must be indexed.
    FolderWatcher(root_dir=root_dir, queue=file_queue).scan_existing()

    assert wait_until_completed(expected_count=2)

    model = RecordingModel()
    retriever = Retriever(
        embedder=embedder,
        qdrant_client=qdrant_client,
        top_k=3,
        data_root=root_dir,
        min_score=0.0,
    )

    yield {
        "user_ids": user_ids,
        "model": model,
        "service": ConversationService(build_agent(retriever, model=model)),
    }

    worker.stop()
    worker_thread.join(timeout=5)


def test_weakly_related_excerpts_are_neither_used_nor_cited(monkeypatch, tmp_path):
    import moodle_ai_agent.agent.retriever as retriever_module
    from langchain_core.documents import Document

    class FakeStore:
        def __init__(self, qdrant_client, user_id):
            pass

        def search(self, query_embedding, limit):
            return [
                (Document(page_content="strong", metadata={"source": "a.html"}), 0.62),
                (Document(page_content="weak", metadata={"source": "b.html"}), 0.19),
            ]

    monkeypatch.setattr(retriever_module, "QdrantStore", FakeStore)
    retriever = retriever_module.Retriever(
        embedder=KeywordEmbeddings(), qdrant_client=None, data_root=tmp_path, min_score=0.25
    )

    assert [c.text for c in retriever.retrieve(1, "question")] == ["strong"]


@pytest.mark.asyncio
async def test_answer_uses_the_users_own_course_materials(indexed_workspace):
    service = indexed_workspace["service"]
    model = indexed_workspace["model"]
    user_id = indexed_workspace["user_ids"][0]

    conversation_id = service.create_conversation(user_id)

    reply = await service.send_message(
        user_id=user_id,
        conversation_id=conversation_id,
        content="What do chloroplasts do during photosynthesis?",
    )

    assert reply.content == "Answer based on [1]."
    assert [source.label for source in reply.sources] == [
        "Biology/photosynthesis.html"
    ]
    assert reply.sources[0].location == "Photosynthesis"

    system_prompt = model.system_prompt()
    assert "Chloroplasts capture light energy" in system_prompt
    assert "Excerpt 1 from Biology/photosynthesis.html (Photosynthesis)" in system_prompt

    # Sources are persisted with the assistant message.
    assistant_message = conversation_database.get_messages(conversation_id)[-1]
    assert assistant_message["role"] == "assistant"
    assert "Biology/photosynthesis.html" in assistant_message["metadata"]


@pytest.mark.asyncio
async def test_users_cannot_retrieve_each_others_materials(indexed_workspace):
    service = indexed_workspace["service"]
    model = indexed_workspace["model"]
    first_user, second_user = indexed_workspace["user_ids"]

    conversation_id = service.create_conversation(second_user)

    reply = await service.send_message(
        user_id=second_user,
        conversation_id=conversation_id,
        content="What do chloroplasts do during photosynthesis?",
    )

    assert [source.label for source in reply.sources] == [
        "Chemistry/acids.html"
    ]
    assert "Chloroplasts" not in model.system_prompt()

    # A user without a conversation of their own cannot borrow someone else's.
    with pytest.raises(ConversationNotFoundError):
        await service.send_message(
            user_id=first_user,
            conversation_id=conversation_id,
            content="Hello",
        )


@pytest.mark.asyncio
async def test_chat_still_answers_when_retrieval_fails(indexed_workspace):
    model = RecordingModel()
    service = ConversationService(
        build_agent(BrokenRetriever(), model=model)
    )
    user_id = indexed_workspace["user_ids"][0]

    conversation_id = service.create_conversation(user_id)

    reply = await service.send_message(
        user_id=user_id,
        conversation_id=conversation_id,
        content="What is photosynthesis?",
    )

    assert reply.content == "Answer based on [1]."
    assert reply.sources == []
    assert "temporarily unavailable" in model.system_prompt()
