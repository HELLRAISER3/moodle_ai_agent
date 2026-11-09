from threading import Thread
from queue import Queue

import moodle_ai_agent.application.databases.user_database as user_database
import moodle_ai_agent.data_preparation.file_processing_jobs_database as file_processing_jobs_database

from moodle_ai_agent.agent.graph import build_agent
from moodle_ai_agent.application.conversation_service import ConversationService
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
        self.folder_watcher = None
        self.file_worker_thread = None
        self.agent = None
        self.conversation_service = None

    def start(self):
        user_database.init_db()
        file_processing_jobs_database.init_db()

        # Shared infrastructure
        self.agent = build_agent()
        self.conversation_service = ConversationService(
            agent=self.agent
        )

        embedder = Embeddings("cpu")
        qdrant_client = QdrantClient(url="http://localhost:6333")
        file_queue = Queue()

        recovered_jobs = (
            file_processing_jobs_database.recover_interrupted_jobs()
        )

        for job_id in recovered_jobs:
            file_queue.put(job_id)

        logger.info(
            "Recovered %s pending file-processing jobs",
            len(recovered_jobs),
        )

        self.folder_watcher = FolderWatcher(
            root_dir=DATA_INGEST_CONFIG["moodle"]["download_dir"],
            queue=file_queue,
        )
        self.folder_watcher.start()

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

        self.moodle_scheduler = MoodleScheduler()
        self.moodle_scheduler.start()

        for user in user_database.get_active_users():
            self.moodle_scheduler.add_user(user["id"])

        self.onboarding_service = Onboarding(
            moodle_scheduler=self.moodle_scheduler,
        )

        logger.info("Application started.")

    def shutdown(self):
        logger.info("Shutting down application...")

        if self.folder_watcher:
            self.folder_watcher.stop()

        if self.moodle_scheduler:
            self.moodle_scheduler.shutdown()

        logger.info("Application stopped.")