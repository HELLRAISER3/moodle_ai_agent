from pathlib import Path

from moodle_ai_agent.data_preparation.data_preparation import parse_and_chunk
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.logger import logger


class FileProcessingWorker:
    def __init__(
        self,
        queue,
        embedder,
        qdrant_client,
    ):
        self.queue = queue
        self.embedder = embedder
        self.qdrant_client = qdrant_client

    def run(self):
        while True:
            user_id, file_path = self.queue.get()

            try:
                file_path = Path(file_path)

                chunks = parse_and_chunk(file_path)

                if not chunks:
                    vector_store = QdrantStore(
                        qdrant_client=self.qdrant_client,
                        user_id=user_id,
                    )

                    vector_store.replace_file_chunks(
                        source=str(file_path),
                        chunks=[],
                        embeddings=[],
                    )

                    continue

                embeddings = self.embedder.embed_documents(
                    [chunk.page_content for chunk in chunks]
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

                logger.info(
                    "Successfully processed %s for user %s",
                    file_path,
                    user_id,
                )
            except Exception:
                logger.exception(
                    "Failed to process %s for user %s",
                    file_path,
                    user_id,
                )
            finally:
                self.queue.task_done()