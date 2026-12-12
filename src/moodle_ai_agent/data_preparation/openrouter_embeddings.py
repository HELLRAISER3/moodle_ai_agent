import threading
from concurrent.futures import ThreadPoolExecutor

from openai import OpenAI

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.enviroment_config import OPENROUTER_API_KEY

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Cohere limits: 96 inputs per request, 2048 characters per input.
MAX_BATCH_SIZE = 96
MAX_INPUT_CHARS = 2000


class OpenRouterEmbeddings:
    """Hosted embeddings. Thread-safe: shared by ingestion workers and chat."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        client=None,
        max_concurrent_requests: int = 8,
        send_input_type: bool | None = None,
    ):
        settings = DATA_PREP_CONFIG["embeddings"]
        self.model_id = model_name or settings["model_name"]
        self.send_input_type = (
            settings.get("send_input_type", False)
            if send_input_type is None
            else send_input_type
        )

        if client is None:
            api_key = api_key or OPENROUTER_API_KEY

            if not api_key:
                raise RuntimeError(
                    "OPENROUTER_API_KEY must be set in the environment or .env file."
                )

            # The SDK retries 429/5xx and connection errors with backoff.
            client = OpenAI(
                api_key=api_key,
                base_url=OPENROUTER_BASE_URL,
                max_retries=8,
                timeout=60,
            )

        self.client = client
        self._slots = threading.BoundedSemaphore(max_concurrent_requests)

    def _embed(self, texts: list[str], input_type: str) -> list[list[float]]:
        extra = {"extra_body": {"input_type": input_type}} if self.send_input_type else {}

        with self._slots:
            response = self.client.embeddings.create(
                model=self.model_id,
                input=[text[:MAX_INPUT_CHARS] for text in texts],
                encoding_format="float",
                **extra,
            )

        items = sorted(response.data, key=lambda item: item.index)

        if len(items) != len(texts):
            raise RuntimeError(
                f"Embedding API returned {len(items)} vectors for {len(texts)} inputs."
            )

        return [item.embedding for item in items]

    def embed_documents(
        self,
        texts: list[str],
        batch_size: int = MAX_BATCH_SIZE,
    ) -> list[list[float]]:
        batch_size = min(batch_size, MAX_BATCH_SIZE)
        batches = [
            texts[start:start + batch_size]
            for start in range(0, len(texts), batch_size)
        ]

        if len(batches) <= 1:
            return [
                vector
                for batch in batches
                for vector in self._embed(batch, "search_document")
            ]

        # Large files (textbooks) have many batches; send a few at once.
        # The semaphore still caps total requests across all workers.
        with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
            results = pool.map(
                lambda batch: self._embed(batch, "search_document"),
                batches,
            )

            return [vector for result in results for vector in result]

    def embed_query(self, query: str) -> list[float]:
        return self._embed([query], "search_query")[0]
