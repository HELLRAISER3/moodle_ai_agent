import time
from pathlib import Path
from queue import Queue
from threading import Thread

import moodle_ai_agent.application.databases.user_database as user_database
import moodle_ai_agent.application.databases.timeline_database as timeline_database
import moodle_ai_agent.data_preparation.file_processing_jobs_database as file_processing_jobs_database

from moodle_ai_agent.agent.graph import build_agent
from moodle_ai_agent.agent.course_outline import CourseOutline
from moodle_ai_agent.agent.documents import DocumentFinder
from moodle_ai_agent.agent.retriever import Retriever
from moodle_ai_agent.agent.timeline_context import TimelineContext
from moodle_ai_agent.application.conversation_service import ConversationService
from moodle_ai_agent.workers.moodle_dl_scheduler import MoodleScheduler
from moodle_ai_agent.workers.folder_watcher import FolderWatcher
from moodle_ai_agent.workers.file_processing_worker import FileProcessingWorker

from moodle_ai_agent.enviroment_config import QDRANT_URL
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG

from moodle_ai_agent.data_preparation.openrouter_embeddings import OpenRouterEmbeddings
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.data_preparation.data_preparation import indexing_signature
from qdrant_client import QdrantClient

from moodle_ai_agent.application.onboarding import Onboarding

from moodle_ai_agent.logger import logger


QDRANT_STARTUP_TIMEOUT_SECONDS = 60
QDRANT_RETRY_INTERVAL_SECONDS = 2
FILE_WORKER_STOP_TIMEOUT_SECONDS = 30


def wait_for_qdrant(
    client: QdrantClient,
    timeout: float = QDRANT_STARTUP_TIMEOUT_SECONDS,
    interval: float = QDRANT_RETRY_INTERVAL_SECONDS,
) -> None:
    """Block until Qdrant answers, e.g. while its container is still booting."""

    deadline = time.monotonic() + timeout

    while True:
        try:
            client.get_collections()
            return
        except Exception as error:
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    f"Qdrant is not reachable after {timeout} seconds."
                ) from error

            logger.warning("Waiting for Qdrant to become available...")
            time.sleep(interval)


class Application:
    def __init__(self):
        self.onboarding_service = None
        self.moodle_scheduler = None
        self.folder_watcher = None
        self.file_worker = None
        self.file_worker_threads = []
        self.embedder = None
        self.qdrant_client = None
        self.retriever = None
        self.agent = None
        self.conversation_service = None

    def start(self):
        try:
            self._start()
        except Exception:
            self.shutdown()
            raise

    def _start(self):
        user_database.init_db()
        timeline_database.init_db()
        file_processing_jobs_database.init_db()

        download_dir = Path(DATA_INGEST_CONFIG["moodle"]["download_dir"])
        download_dir.mkdir(parents=True, exist_ok=True)

        # Shared infrastructure
        self.qdrant_client = QdrantClient(
            url=QDRANT_URL or DATA_PREP_CONFIG["qdrant"]["url"]
        )
        wait_for_qdrant(self.qdrant_client)

        self.embedder = OpenRouterEmbeddings()

        self.retriever = Retriever(
            embedder=self.embedder,
            qdrant_client=self.qdrant_client,
        )
        self.agent = build_agent(
            self.retriever,
            course_outline=CourseOutline(),
            document_finder=DocumentFinder(self.qdrant_client),
            timeline_context=TimelineContext(),
        )
        self.conversation_service = ConversationService(
            agent=self.agent
        )

        file_queue = Queue()

        self._prune_missing_files()

        # Files indexed with another model or other indexing rules must be re-indexed.
        indexing_version = indexing_signature(self.embedder.model_id)
        stale_jobs = file_processing_jobs_database.requeue_stale_jobs(
            indexing_version
        )

        if stale_jobs:
            logger.info(
                "Re-indexing %s files for %s",
                stale_jobs,
                indexing_version,
            )

        recovered_jobs = (
            file_processing_jobs_database.recover_interrupted_jobs()
        )

        for job_id in recovered_jobs:
            file_queue.put(job_id)

        logger.info(
            "Recovered %s pending file-processing jobs",
            len(recovered_jobs),
        )

        self.file_worker = FileProcessingWorker(
            queue=file_queue,
            embedder=self.embedder,
            qdrant_client=self.qdrant_client,
        )

        worker_count = DATA_PREP_CONFIG.get("indexing", {}).get("workers", 8)

        for number in range(worker_count):
            thread = Thread(
                target=self.file_worker.run,
                name=f"file-worker-{number}",
                daemon=True,
            )
            thread.start()
            self.file_worker_threads.append(thread)

        self.folder_watcher = FolderWatcher(
            root_dir=download_dir,
            queue=file_queue,
        )
        self.folder_watcher.start()

        # Index files downloaded while the application was not running.
        self.folder_watcher.scan_existing()

        self.moodle_scheduler = MoodleScheduler()
        self.moodle_scheduler.start()

        for user in user_database.get_active_users():
            self.moodle_scheduler.add_user(user["id"])

        self.onboarding_service = Onboarding(
            moodle_scheduler=self.moodle_scheduler,
        )

        logger.info("Application started.")

    def indexing_progress(self, user_id: int) -> dict[str, int]:
        """File counts for a user: total, completed, failed and remaining."""
        return file_processing_jobs_database.get_indexing_progress(user_id)

    def _prune_missing_files(self) -> None:
        """Forget files that were deleted while the app was down: their jobs
        would only fail, and their vectors would keep answering questions."""
        missing = [
            job
            for job in file_processing_jobs_database.get_all_jobs()
            if not Path(job[2]).is_file()
        ]

        if not missing:
            return

        removed = []

        for job_id, user_id, file_path in missing:
            try:
                QdrantStore(self.qdrant_client, user_id).replace_file_chunks(
                    source=file_path, chunks=[], embeddings=[]
                )
            except Exception:
                # Keep the job so cleanup is retried on the next start.
                logger.exception("Could not remove vectors of %s", file_path)
                continue

            removed.append(job_id)

        file_processing_jobs_database.delete_jobs(removed)

        logger.info("Removed %s indexed files that no longer exist on disk", len(removed))

    def shutdown(self):
        """Stop everything that was started. Safe to call more than once."""
        logger.info("Shutting down application...")

        folder_watcher, self.folder_watcher = self.folder_watcher, None
        moodle_scheduler, self.moodle_scheduler = self.moodle_scheduler, None
        file_worker, self.file_worker = self.file_worker, None
        file_worker_threads, self.file_worker_threads = self.file_worker_threads, []
        qdrant_client, self.qdrant_client = self.qdrant_client, None

        if folder_watcher:
            folder_watcher.stop()

        if moodle_scheduler:
            moodle_scheduler.shutdown()

        if file_worker:
            file_worker.stop()

        deadline = time.monotonic() + FILE_WORKER_STOP_TIMEOUT_SECONDS

        for thread in file_worker_threads:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))

            if thread.is_alive():
                logger.warning("File processing worker %s did not stop in time.", thread.name)

        if qdrant_client:
            qdrant_client.close()

        logger.info("Application stopped.")
