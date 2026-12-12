from moodle_ai_agent.logger import logger
from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG

# For accessing HF token
from dotenv import load_dotenv
load_dotenv()

import threading

from sentence_transformers import SentenceTransformer


class Embeddings:
    """Embedding model shared by the ingestion worker and chat retrieval.

    Concurrent encode() calls on one model are not safe (fast tokenizers raise
    "Already borrowed"), so every call is serialized with a lock. Documents are
    encoded one batch at a time so a query never waits behind a whole file.
    """

    def __init__(self, device: str = "cpu"):
        self.model = SentenceTransformer(
            DATA_PREP_CONFIG["embeddings"]["model_name"],
            device=device,
        )
        self._lock = threading.Lock()

    def _encode(self, inputs, batch_size: int):
        with self._lock:
            return self.model.encode(
                inputs,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )

    def embed_documents(
        self,
        texts: list[str],
        batch_size: int = 32,
    ) -> list[list[float]]:
        """Generate embeddings for documents."""

        # Batching similar lengths together avoids padding waste.
        order = sorted(range(len(texts)), key=lambda index: len(texts[index]))
        embeddings: list[list[float]] = [[] for _ in texts]

        for start in range(0, len(order), batch_size):
            indices = order[start:start + batch_size]
            batch = [f"passage: {texts[index]}" for index in indices]

            for index, vector in zip(indices, self._encode(batch, batch_size).tolist()):
                embeddings[index] = vector

        return embeddings

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a search query."""

        return self._encode(f"query: {query}", batch_size=1).tolist()
