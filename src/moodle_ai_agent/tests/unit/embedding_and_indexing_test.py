import threading
from queue import Queue
from types import SimpleNamespace

import pytest

from moodle_ai_agent.data_preparation import (
    file_processing_jobs_database as jobs_db,
)
from moodle_ai_agent.data_preparation.openrouter_embeddings import (
    MAX_BATCH_SIZE,
    MAX_INPUT_CHARS,
    OpenRouterEmbeddings,
)
import moodle_ai_agent.workers.file_processing_worker as worker_module
from moodle_ai_agent.workers.file_processing_worker import FileProcessingWorker
from moodle_ai_agent.workers.folder_watcher import FolderWatcher


class FakeEmbeddingsClient:
    """Mimics client.embeddings.create(); returns results out of order."""

    def __init__(self):
        self.calls = []
        self.embeddings = SimpleNamespace(create=self.create)

    def create(self, model, input, encoding_format, extra_body=None):
        self.calls.append(
            {
                "model": model,
                "input": list(input),
                "input_type": (extra_body or {}).get("input_type"),
            }
        )

        # The vector of each input is [its length], reversed to test re-ordering.
        data = [
            SimpleNamespace(index=index, embedding=[float(len(text))])
            for index, text in enumerate(input)
        ]

        return SimpleNamespace(data=list(reversed(data)))


def make_embedder(send_input_type=True):
    client = FakeEmbeddingsClient()

    return (
        OpenRouterEmbeddings(
            model_name="test/model", client=client, send_input_type=send_input_type
        ),
        client,
    )


def test_documents_are_batched_ordered_and_truncated():
    embedder, client = make_embedder()
    texts = ["a" * (index + 1) for index in range(MAX_BATCH_SIZE + 4)]
    texts[0] = "x" * (MAX_INPUT_CHARS + 500)

    vectors = embedder.embed_documents(texts)

    # Batches may be sent concurrently, so only their sizes are deterministic.
    assert sorted(len(call["input"]) for call in client.calls) == [4, MAX_BATCH_SIZE]
    assert {call["input_type"] for call in client.calls} == {"search_document"}
    assert vectors[0] == [float(MAX_INPUT_CHARS)]
    assert vectors[1:] == [[float(len(text))] for text in texts[1:]]


def test_query_uses_query_input_type():
    embedder, client = make_embedder()

    assert embedder.embed_query("hello") == [5.0]
    assert client.calls[0]["input_type"] == "search_query"


def test_input_type_is_not_sent_unless_the_model_needs_it():
    embedder, client = make_embedder(send_input_type=False)

    embedder.embed_query("hello")
    embedder.embed_documents(["hello"])

    assert [call["input_type"] for call in client.calls] == [None, None]


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs_db, "DB_PATH", tmp_path / "jobs.db")
    jobs_db.init_db()

    return tmp_path


def add_job(path, content, user_id="1"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    stat = path.stat()

    return jobs_db.register_file_job(user_id, str(path), stat.st_size, stat.st_mtime_ns)


def complete(job_id, model):
    assert jobs_db.mark_job_processing(job_id)
    assert jobs_db.mark_job_completed(job_id, embedding_model=model)


def test_files_indexed_with_another_model_are_requeued(jobs):
    old = add_job(jobs / "old.html", "<p>old</p>")
    current = add_job(jobs / "current.html", "<p>current</p>")
    complete(old, "old-model")
    complete(current, "new-model")

    assert jobs_db.requeue_stale_jobs("new-model") == 1
    assert jobs_db.get_job(old)["job_status"] == "pending"
    assert jobs_db.get_job(current)["job_status"] == "completed"


def test_pending_jobs_are_recovered_smallest_file_first(jobs):
    big = add_job(jobs / "big.html", "x" * 500)
    small = add_job(jobs / "small.html", "x")
    medium = add_job(jobs / "medium.html", "x" * 50)

    assert jobs_db.recover_interrupted_jobs() == [small, medium, big]


def test_indexing_progress_counts_per_user(jobs):
    done = add_job(jobs / "1" / "done.html", "a", user_id="1")
    add_job(jobs / "1" / "waiting.html", "b", user_id="1")
    add_job(jobs / "2" / "other.html", "c", user_id="2")
    complete(done, "model")

    assert jobs_db.get_indexing_progress("1") == {
        "total": 2,
        "completed": 1,
        "failed": 0,
        "remaining": 1,
    }
    assert jobs_db.get_indexing_progress("3")["total"] == 0


def test_startup_scan_queues_smallest_files_first(jobs):
    root = jobs / "data"
    add_job(root / "1" / "big.html", "<p>" + "x" * 500 + "</p>")
    add_job(root / "1" / "small.html", "<p>x</p>")
    # Fresh files that are not in the jobs database yet.
    (root / "1" / "new_big.html").write_text("<p>" + "x" * 900 + "</p>", encoding="utf-8")
    (root / "1" / "new_small.html").write_text("<p>y</p>", encoding="utf-8")

    queue = Queue()
    FolderWatcher(root_dir=root, queue=queue).scan_existing()

    queued_names = [
        jobs_db.get_job(queue.get_nowait())["file_path"].rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
        for _ in range(queue.qsize())
    ]

    assert queued_names == ["new_small.html", "new_big.html"]


def test_several_workers_share_the_queue_and_all_stop(jobs, monkeypatch):
    seen_threads = set()
    lock = threading.Lock()

    class SlowEmbeddings:
        model_id = "model"

        def embed_documents(self, texts):
            with lock:
                seen_threads.add(threading.current_thread().name)

            # Keep each worker busy so jobs spread across threads.
            threading.Event().wait(0.1)

            return [[0.0] for _ in texts]

    class StoreSpy:
        def __init__(self, qdrant_client, user_id):
            pass

        def replace_file_chunks(self, source, chunks, embeddings):
            pass

    monkeypatch.setattr(worker_module, "QdrantStore", StoreSpy)

    queue = Queue()
    worker = FileProcessingWorker(queue=queue, embedder=SlowEmbeddings(), qdrant_client=None)
    threads = [
        threading.Thread(target=worker.run, name=f"w{number}", daemon=True)
        for number in range(3)
    ]
    for thread in threads:
        thread.start()

    for number in range(6):
        job_id = add_job(jobs / f"file{number}.html", f"<h1>T</h1><p>content {number}</p>")
        queue.put(job_id)

    deadline = threading.Event()
    for _ in range(100):
        if jobs_db.get_indexing_progress("1")["completed"] == 6:
            break
        deadline.wait(0.1)

    assert jobs_db.get_indexing_progress("1")["completed"] == 6
    assert len(seen_threads) > 1

    worker.stop()

    for thread in threads:
        thread.join(timeout=5)

    assert not any(thread.is_alive() for thread in threads)
