import re
from uuid import uuid5, NAMESPACE_URL

from moodle_ai_agent.logger import logger
from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG

from qdrant_client import QdrantClient, models
from langchain_core.documents import Document


class QdrantStore:
    VECTOR_SIZE = DATA_PREP_CONFIG["embeddings"]["n_dim"]
    QDRANT_URL = DATA_PREP_CONFIG["qdrant"]["url"]
    # Part of the collection name so a new embedding model never meets
    # vectors of another size or meaning.
    MODEL_TAG = re.sub(
        r"[^a-z0-9]+", "_", DATA_PREP_CONFIG["embeddings"]["model_name"].lower()
    ).strip("_")

    def __init__(
        self,
        qdrant_client: QdrantClient,
        user_id: str,
    ):
        self.client = qdrant_client
        self.user_id = user_id

        collection_suffix = uuid5(
            NAMESPACE_URL, str(user_id)
        ).hex

        self.collection_name = f"moodle_{collection_suffix}_{self.MODEL_TAG}"


        if not self.client.collection_exists(self.collection_name):
            logger.info(f"Creating new qdrant collection: {self.collection_name}")
            try:
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=self.VECTOR_SIZE,
                        distance=models.Distance.COSINE,
                    ),
                )
            except Exception:
                # The ingestion worker and chat retrieval may create the same
                # collection concurrently; the loser must not fail.
                if not self.client.collection_exists(self.collection_name):
                    raise

    def _build_points(
        self,
        chunks: list[Document],
        embeddings: list[list[float]],
    ) -> list[models.PointStruct]:

        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings count mismatch.")

        points = []

        for chunk, embedding in zip(chunks, embeddings):
            source = str(chunk.metadata["source"])
            chunk_index = chunk.metadata["chunk_index"]

            point_id = uuid5(
                NAMESPACE_URL,
                f"{self.user_id}:{source}:{chunk_index}",
            )

            payload = {
                **chunk.metadata,
                "text": chunk.page_content,
            }

            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload=payload,
                )
            )

        return points

    def add_chunks(
        self,
        chunks: list[Document],
        embeddings: list[list[float]],
    ) -> None:
        """Add new chunks without deleting existing points."""

        if not chunks:
            return

        points = self._build_points(chunks, embeddings)

        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True,
        )

    def replace_file_chunks(
        self,
        source: str,
        chunks: list[Document],
        embeddings: list[list[float]],
    ) -> None:
        """Replace all indexed chunks belonging to one file."""
        chunks = chunks or []
        embeddings = embeddings or []

        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings count mismatch.")

        if any(
            str(chunk.metadata["source"]) != source
            for chunk in chunks
        ):
            raise ValueError("Chunks contain a different source file.")

        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="source",
                            match=models.MatchValue(value=source),
                        )
                    ]
                )
            ),
            wait=True,
        )

        if not chunks:
            logger.info("No content to index for %s; stale chunks removed.", source)
            return

        points = self._build_points(chunks, embeddings)

        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True,
        )
        logger.info(f"New points are upserted!")  

    def file_text(self, source: str, max_chars: int) -> tuple[str, bool]:
        """The indexed text of one file in reading order, cut at max_chars.

        Returns (text, truncated). Empty if the file has no indexed content."""
        points, _ = self.client.scroll(
            collection_name=self.collection_name,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="source",
                        match=models.MatchValue(value=source),
                    )
                ]
            ),
            limit=1000,
            with_payload=True,
            with_vectors=False,
        )

        payloads = sorted(
            (point.payload or {} for point in points),
            key=lambda payload: payload.get("chunk_index", 0),
        )
        text = "\n\n".join(payload.get("text", "") for payload in payloads).strip()

        if len(text) <= max_chars:
            return text, False

        return text[:max_chars].rsplit(" ", 1)[0] + " …", True

    def search( 
        self,
        query_embedding: list[float],
        limit: int = 5,
    ) -> list[tuple[Document, float]]:

        results = self.client.query_points(
            collection_name=self.collection_name,
            query=query_embedding,
            limit=limit,
            with_payload=True,
        )

        documents = []

        for point in results.points:
            payload = point.payload or {}

            document = Document(
                page_content=payload["text"],
                metadata={
                    key: value
                    for key, value in payload.items()
                    if key != "text"
                },
            )

            documents.append((document, point.score))

        return documents

    def clear(self):
        logger.info("Clearing qdrant collection: {self.collection_name}! Bye Bye")
        self.client.delete_collection(self.collection_name)
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=models.VectorParams(
                size=self.VECTOR_SIZE,
                distance=models.Distance.COSINE,
            ),
        )

    def close(self):
        logger.info("Closing the connection with Qdrant! Bye bye")
        self.client.close()
