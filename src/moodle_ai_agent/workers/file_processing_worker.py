from pathlib import Path
import threading

from moodle_ai_agent.data_preparation.data_preparation import (
    context_header,
    indexing_signature,
    parse_and_chunk,
)
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.data_preparation.file_processing_jobs_database import (
    get_job,
    mark_job_processing,
    mark_job_completed,
    mark_job_failed,
)
from moodle_ai_agent.logger import logger


class FileProcessingWorker:
    def __init__(self, queue, embedder, qdrant_client, retry_delay: float = 30.0):
        self.queue = queue
        self.embedder = embedder
        self.qdrant_client = qdrant_client
        self.retry_delay = retry_delay

        self._stopped = threading.Event()
        self._timers: set[threading.Timer] = set()
        self._timers_lock = threading.Lock()

    def run(self):
        """Process jobs until stopped. Several threads may run this concurrently."""
        while True:
            job_id = self.queue.get()

            try:
                if job_id is None or self._stopped.is_set():
                    # Wake sibling runners blocked on the queue. A job left
                    # unprocessed here stays 'pending' and is recovered on restart.
                    self.queue.put(None)
                    return

                self._process(job_id)

            finally:
                self.queue.task_done()

    def stop(self):
        """Ask run() to exit after the current job and cancel pending retries."""
        self._stopped.set()

        with self._timers_lock:
            for timer in self._timers:
                timer.cancel()
            self._timers.clear()

        self.queue.put(None)

    def _process(self, job_id: int):
        try:
            # Prevent duplicate queue entries from processing the same job.
            if not mark_job_processing(job_id):
                return

            job = get_job(job_id)

            if job is None:
                logger.warning("Job %s does not exist", job_id)
                return

            user_id = job["user_id"]
            file_path = Path(job["file_path"])

            if not file_path.is_file():
                raise FileNotFoundError(
                    f"File no longer exists: {file_path}"
                )

            chunks = parse_and_chunk(file_path)

            header = context_header(file_path, user_id)
            embeddings = (
                self.embedder.embed_documents(
                    [f"{header}\n{chunk.page_content}" for chunk in chunks]
                )
                if chunks else []
            )

            vector_store = QdrantStore(
                qdrant_client=self.qdrant_client,
                user_id=user_id,
            )

            vector_store.replace_file_chunks(
                source=str(file_path),
                chunks=chunks,
                embeddings=embeddings,
            )

            if mark_job_completed(
                job_id,
                embedding_model=indexing_signature(
                    getattr(self.embedder, "model_id", None)
                ),
            ):
                logger.info(
                    "Successfully processed job %s: %s",
                    job_id,
                    file_path,
                )
            else:
                logger.info(
                    "File changed while processing job %s; it will be re-indexed: %s",
                    job_id,
                    file_path,
                )

        except Exception as e:
            logger.exception("Failed to process job %s", job_id)

            try:
                status = mark_job_failed(job_id, str(e))
            except Exception:
                logger.exception(
                    "Failed to update status for job %s",
                    job_id,
                )
                return

            if status == "pending":
                self._schedule_retry(job_id)

    def _schedule_retry(self, job_id: int):
        if self._stopped.is_set():
            return

        def requeue():
            with self._timers_lock:
                self._timers.discard(timer)

            if not self._stopped.is_set():
                self.queue.put(job_id)

        timer = threading.Timer(self.retry_delay, requeue)
        timer.daemon = True

        with self._timers_lock:
            self._timers.add(timer)

        timer.start()

        logger.info(
            "Job %s will be retried in %s seconds",
            job_id,
            self.retry_delay,
        )
