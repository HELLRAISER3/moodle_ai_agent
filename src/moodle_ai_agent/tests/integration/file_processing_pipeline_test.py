import shutil
import time

from pathlib import Path
from queue import Queue
from threading import Thread

import pytest

from moodle_ai_agent.data_preparation import (
    file_processing_jobs_database as jobs_db,
)
from moodle_ai_agent.workers.folder_watcher import FolderWatcher
from moodle_ai_agent.workers.file_processing_worker import FileProcessingWorker

import moodle_ai_agent.workers.file_processing_worker as worker_module


FIXTURES_DIR = Path(__file__).parents[1] / "fixtures" / "test_course_dir"


class FakeEmbeddings:
    """Avoid loading the real embedding model during this integration test."""

    def embed_documents(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]


class FakeQdrantStore:
    """Replace Qdrant while keeping the worker's storage interface."""

    processed_files = {}

    def __init__(self, qdrant_client, user_id):
        self.user_id = user_id

    def replace_file_chunks(self, source, chunks, embeddings):
        self.processed_files[source] = {
            "chunks": chunks,
            "embeddings": embeddings,
            "user_id": self.user_id,
        }


def wait_until_completed(expected_count, timeout=30):
    """Wait until the expected number of jobs are completed."""

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        with jobs_db.get_db_connection() as conn:
            completed = conn.execute(
                """
                SELECT COUNT(*)
                FROM file_processing_jobs
                WHERE job_status = 'completed'
                """
            ).fetchone()[0]

        if completed == expected_count:
            return True

        time.sleep(0.1)

    return False


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    # Use an isolated SQLite database for every test.
    monkeypatch.setattr(
        jobs_db,
        "DB_PATH",
        tmp_path / "test_jobs.db",
    )

    jobs_db.init_db()

    # Reset fake storage.
    FakeQdrantStore.processed_files = {}

    # Replace QdrantStore inside the worker module.
    monkeypatch.setattr(
        worker_module,
        "QdrantStore",
        FakeQdrantStore,
    )

    # Create user workspace.
    root_dir = tmp_path / "data"
    user_dir = root_dir / "1"
    user_dir.mkdir(parents=True)

    # Copy all fixture files into the user's workspace.
    shutil.copytree(
        FIXTURES_DIR,
        user_dir,
        dirs_exist_ok=True,
    )

    file_queue = Queue()

    watcher = FolderWatcher(
        root_dir=root_dir,
        queue=file_queue,
    )

    worker = FileProcessingWorker(
        queue=file_queue,
        embedder=FakeEmbeddings(),
        qdrant_client=None,
    )

    worker_thread = Thread(
        target=worker.run,
        daemon=True,
    )
    worker_thread.start()

    yield {
        "root_dir": root_dir,
        "user_dir": user_dir,
        "queue": file_queue,
        "watcher": watcher,
    }

    # Stop the watcher.
    watcher.stop() if watcher.observer.is_alive() else None

    # The worker currently supports a None job ID as a no-op.
    file_queue.put(None)
    worker_thread.join(timeout=2)


def test_five_files_are_registered_and_processed(pipeline):
    watcher = pipeline["watcher"]
    user_dir = pipeline["user_dir"]

    files = [
        path
        for path in user_dir.rglob("*")
        if path.is_file()
        and path.suffix.lower() in worker_module.__dict__.get(
            "SUPPORTED_EXTENSIONS", []
        )
    ]

    # Use the configured extension list from the watcher.
    from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG

    files = [
        path for path in user_dir.rglob("*")
        if path.is_file()
        and path.suffix.lower() in DATA_PREP_CONFIG["supported_extensions"]
    ]

    assert len(files) == 4, (
        f"Expected 4 supported fixture files, found {len(files)}"
    )

    # Register each file twice to simulate duplicate watchdog events.
    for file_path in files:
        watcher.enqueue(file_path)
        watcher.enqueue(file_path)

    # Wait for all jobs to finish.
    assert wait_until_completed(expected_count=4), (
        "Not all files were processed within the timeout"
    )

    # Check database.
    with jobs_db.get_db_connection() as conn:
        jobs = conn.execute(
            "SELECT * FROM file_processing_jobs"
        ).fetchall()

    assert len(jobs) == 4

    assert all(
        job["job_status"] == "completed"
        for job in jobs
    )

    # Check that all files reached storage.
    assert len(FakeQdrantStore.processed_files) == 4

    for file_path in files:
        assert str(file_path) in FakeQdrantStore.processed_files