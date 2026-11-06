from threading import Thread
from queue import Queue
import time

from moodle_ai_agent.application.user_database import (
    init_db,
    get_active_users,
)
from moodle_ai_agent.workers.moodle_dl_scheduler import MoodleScheduler
from moodle_ai_agent.workers.folder_watcher import FolderWatcher
from moodle_ai_agent.workers.file_processing_worker import FileProcessingWorker

from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG

from moodle_ai_agent.data_preparation.embeddings import Embeddings
from qdrant_client import QdrantClient

from moodle_ai_agent.application.onboarding import Onboarding

from moodle_ai_agent.logger import logger


class Application:
    def __init__(self):
        self.onboarding_service = None
        self.moodle_scheduler = None

    def start(self):
        init_db()

        # Shared infrastructure
        embedder = Embeddings("cpu")
        qdrant_client = QdrantClient(url="http://localhost:6333")

        file_queue = Queue()

        file_worker = FileProcessingWorker(
            queue=file_queue,
            embedder=embedder,
            qdrant_client=qdrant_client,
        )
        self.file_worker_thread = Thread(
            target=file_worker.run,
            daemon=True,
        )
        self.file_worker_thread.start()

        # Folder watcher
        self.folder_watcher = FolderWatcher(
            root_dir=DATA_INGEST_CONFIG["moodle"]["download_dir"],
            queue=file_queue,
        )
        self.folder_watcher.start()

        # Scheduler
        self.moodle_scheduler = MoodleScheduler()
        self.moodle_scheduler.start()

        for user in get_active_users():
            self.moodle_scheduler.add_user(user["id"])

        # Onboarding
        self.onboarding_service = Onboarding(
            moodle_scheduler=self.moodle_scheduler,
        )

        logger.info("Application started.")

    def shutdown(self):
        self.folder_watcher.stop()
        self.moodle_scheduler.shutdown()
        logger.info("Application stopped.")