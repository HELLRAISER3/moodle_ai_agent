import logging
import subprocess
import threading
import time
from queue import Queue

import pytest

from moodle_ai_agent.data_preparation import (
    file_processing_jobs_database as jobs_db,
)
from moodle_ai_agent.moodle import run_moodle
import moodle_ai_agent.workers.file_processing_worker as worker_module
from moodle_ai_agent.workers.file_processing_worker import FileProcessingWorker

HTML = "<html><body><h1>Title</h1><p>Some course content.</p></body></html>"


class StoreSpy:
    replaced = []

    def __init__(self, qdrant_client, user_id):
        pass

    def replace_file_chunks(self, source, chunks, embeddings):
        self.replaced.append(source)


class FlakyEmbeddings:
    """Fails on the first call, then works."""

    def __init__(self):
        self.calls = 0

    def embed_documents(self, texts):
        self.calls += 1

        if self.calls == 1:
            raise RuntimeError("temporary embedding failure")

        return [[0.0] for _ in texts]


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs_db, "DB_PATH", tmp_path / "jobs.db")
    jobs_db.init_db()

    StoreSpy.replaced = []
    monkeypatch.setattr(worker_module, "QdrantStore", StoreSpy)

    return tmp_path


def register(path):
    stat = path.stat()

    return jobs_db.register_file_job("1", str(path), stat.st_size, stat.st_mtime_ns)


def wait_for_status(job_id, status, timeout=10):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if jobs_db.get_job(job_id)["job_status"] == status:
            return True

        time.sleep(0.05)

    return False


def test_job_is_not_completed_if_file_changed_while_processing(jobs):
    path = jobs / "lecture.html"
    path.write_text(HTML, encoding="utf-8")

    job_id = register(path)
    assert jobs_db.mark_job_processing(job_id)

    # The file changes while the worker is busy with the old version.
    path.write_text(HTML + "<p>More content.</p>", encoding="utf-8")
    assert register(path) == job_id

    assert jobs_db.mark_job_completed(job_id) is False
    assert jobs_db.mark_job_failed(job_id, "stale error") is None
    assert jobs_db.get_job(job_id)["job_status"] == "pending"


def test_failed_job_is_retried_and_worker_stops(jobs):
    path = jobs / "lecture.html"
    path.write_text(HTML, encoding="utf-8")

    embedder = FlakyEmbeddings()
    queue = Queue()
    worker = FileProcessingWorker(
        queue=queue,
        embedder=embedder,
        qdrant_client=None,
        retry_delay=0.05,
    )
    thread = threading.Thread(target=worker.run, daemon=True)
    thread.start()

    job_id = register(path)
    queue.put(job_id)

    assert wait_for_status(job_id, "completed")
    assert embedder.calls == 2
    assert jobs_db.get_job(job_id)["attempts"] == 1
    assert StoreSpy.replaced == [str(path)]

    worker.stop()
    thread.join(timeout=5)
    assert not thread.is_alive()


def test_moodle_dl_timeout_returns_error_code(monkeypatch):
    monkeypatch.setattr(run_moodle, "_moodle_dl_command", lambda: ["moodle-dl"])

    def timing_out(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="moodle-dl", timeout=1)

    monkeypatch.setattr(run_moodle.subprocess, "run", timing_out)

    assert run_moodle.run_moodle_dl("data/1", []) != 0


def test_moodle_password_is_not_logged(monkeypatch, caplog):
    monkeypatch.setattr(run_moodle, "_moodle_dl_command", lambda: ["moodle-dl"])
    monkeypatch.setattr(
        run_moodle.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0),
    )

    with caplog.at_level(logging.INFO):
        run_moodle.run_moodle_dl(
            "data/1",
            ["--username", "student", "--password", "s3cret-value", "--new-token"],
        )

    assert "s3cret-value" not in caplog.text
    assert "student" in caplog.text
