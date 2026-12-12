import asyncio
from dataclasses import dataclass
from pathlib import Path

from qdrant_client import QdrantClient

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG


@dataclass(frozen=True)
class Source:
    label: str
    location: str
    score: float


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    source: Source


def _describe_location(metadata: dict) -> str:
    parts = []

    if metadata.get("page"):
        parts.append(f"page {metadata['page']}")

    if metadata.get("slide"):
        parts.append(f"slide {metadata['slide']}")

    heading = metadata.get("heading") or metadata.get("title")

    if heading:
        parts.append(str(heading))

    return ", ".join(parts)


class Retriever:
    """Searches one user's indexed course materials."""

    def __init__(
        self,
        embedder,
        qdrant_client: QdrantClient,
        top_k: int | None = None,
        data_root: Path | None = None,
        min_score: float | None = None,
    ):
        settings = DATA_PREP_CONFIG["retrieval"]

        self.embedder = embedder
        self.qdrant_client = qdrant_client
        self.top_k = settings["top_k"] if top_k is None else top_k
        self.min_score = settings["min_score"] if min_score is None else min_score
        self.data_root = Path(
            data_root or DATA_INGEST_CONFIG["moodle"]["download_dir"]
        ).resolve()

    def _label(self, source: str, user_id: int | str) -> str:
        """Path relative to the user's workspace, so server paths never leak."""
        path = Path(source)

        try:
            return path.relative_to(self.data_root / str(user_id)).as_posix()
        except ValueError:
            return path.name

    def retrieve(self, user_id: int | str, query: str) -> list[RetrievedChunk]:
        query_embedding = self.embedder.embed_query(query)

        store = QdrantStore(
            qdrant_client=self.qdrant_client,
            user_id=str(user_id),
        )

        results = store.search(query_embedding, limit=self.top_k)

        return [
            RetrievedChunk(
                text=document.page_content,
                source=Source(
                    label=self._label(document.metadata.get("source", ""), user_id),
                    location=_describe_location(document.metadata),
                    score=float(score),
                ),
            )
            for document, score in results
            if score >= self.min_score
        ]

    async def aretrieve(
        self,
        user_id: int | str,
        query: str,
    ) -> list[RetrievedChunk]:
        # Embedding and Qdrant calls are blocking.
        return await asyncio.to_thread(self.retrieve, user_id, query)
