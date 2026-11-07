from pathlib import Path

from moodle_ai_agent.data_preparation.data_preparation import parse_and_chunk
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.data_preparation.file_processing_jobs_database import (
    get_job,
    mark_job_processing,
    mark_job_completed,
    mark_job_failed,
)
from moodle_ai_agent.logger import logger


class FileProcessingWorker:
    def __init__(self, queue, embedder, qdrant_client):
        self.queue = queue
        self.embedder = embedder
        self.qdrant_client = qdrant_client

    def run(self):
        while True:
            job_id = self.queue.get()

            try:
                # Prevent duplicate queue entries from processing the same job.
                if not mark_job_processing(job_id):
                    continue

                job = get_job(job_id)

                if job is None:
                    logger.warning("Job %s does not exist", job_id)
                    continue

                user_id = job["user_id"]
                file_path = Path(job["file_path"])

                if not file_path.is_file():
                    raise FileNotFoundError(
                        f"File no longer exists: {file_path}"
                    )

                chunks = parse_and_chunk(file_path)

                embeddings = (
                    self.embedder.embed_documents(
                        [chunk.page_content for chunk in chunks]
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

                mark_job_completed(job_id)

                logger.info(
                    "Successfully processed job %s: %s",
                    job_id,
                    file_path,
                )

            except Exception as e:
                logger.exception("Failed to process job %s", job_id)

                try:
                    mark_job_failed(job_id, str(e))
                except Exception:
                    logger.exception(
                        "Failed to update status for job %s",
                        job_id,
                    )

            finally:
                self.queue.task_done()