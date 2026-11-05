from moodle_ai_agent.logger import logger
from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG

# For accessing HF token
from dotenv import load_dotenv
load_dotenv()

from sentence_transformers import SentenceTransformer


class Embeddings:
    def __init__(self, device: str = "cpu"):
        self.model = SentenceTransformer(
            DATA_PREP_CONFIG["embeddings"]["model_name"],
            device=device,
        )

    def embed_documents(
        self,
        texts: list[str],
        batch_size: int = 32,
    ) -> list[list[float]]:
        """Generate embeddings for documents."""

        embeddings = self.model.encode(
            [f"passage: {text}" for text in texts],
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )

        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a search query."""

        embedding = self.model.encode(
            f"query: {query}",
            normalize_embeddings=True,
            convert_to_numpy=True,
        )

        return embedding.tolist()
