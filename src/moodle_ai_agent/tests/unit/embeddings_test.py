import threading

import numpy as np

from moodle_ai_agent.data_preparation.embeddings import Embeddings


class FakeModel:
    def encode(self, inputs, **kwargs):
        # One vector per input, carrying the input's own text length.
        return np.array([[float(len(text))] for text in inputs])


def test_embed_documents_keeps_input_order_when_sorting_by_length():
    embedder = Embeddings.__new__(Embeddings)
    embedder.model = FakeModel()
    embedder._lock = threading.Lock()

    texts = ["a" * 30, "b", "c" * 10, "d" * 200, "e" * 5]

    vectors = embedder.embed_documents(texts, batch_size=2)

    # "passage: " prefix adds 9 characters to every text.
    assert vectors == [[len(text) + 9.0] for text in texts]
