"""Finds documents the student refers to by name ("the document Law What is it") and
loads their whole text, so the model works from the real file instead of 5 loosely
related excerpts."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from qdrant_client import QdrantClient

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.utils.names import clean_moodle_name

STEM_LENGTH = 5
MIN_COVERAGE = 0.6
# Words that describe the request or the kind of material rather than naming a document
# ("make assignments for the self-study of ..."); in stemmed form. Matching on them would
# attach every "Завдання для самостійної роботи" file of every course.
GENERIC = {
    "завда", "самос", "робот", "практ", "лекці", "семін", "питан", "вправ", "модул", "курс", "докум",
    "файл", "текст", "матер", "занят", "контр", "підсу", "зроби", "будь", "ласк", "тест", "тема",
    "task", "tasks", "exerc", "quest", "unit", "theme", "topic", "modul", "lectu", "lesso", "assig",
    "docum", "file", "text", "homew", "cours", "answe", "check", "test",
}
STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "are", "was", "its", "not", "you", "your",
    "для", "про", "або", "але", "що", "як", "це", "цей", "ця", "той", "при", "над", "під", "між",
}


@dataclass(frozen=True)
class AttachedDocument:
    label: str
    text: str
    truncated: bool


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())


def _keys(words: list[str]) -> set[str]:
    """Comparable word forms: numbers exactly, other words by their first letters, so that
    "системи" and "system" style endings do not prevent a match. Very short words are ignored."""
    keys = {
        word if word.isdigit() else word[:STEM_LENGTH]
        for word in words
        if (word.isdigit() or len(word) >= 3) and word not in STOPWORDS
    }

    return keys - GENERIC


class DocumentFinder:
    def __init__(
        self,
        qdrant_client: QdrantClient,
        data_root: Path | None = None,
        max_documents: int = 3,
        max_chars: int = 16000,
        per_document_chars: int = 10000,
    ):
        self.qdrant_client = qdrant_client
        self.data_root = Path(
            data_root or DATA_INGEST_CONFIG["moodle"]["download_dir"]
        ).resolve()
        self.max_documents = max_documents
        self.max_chars = max_chars
        self.per_document_chars = per_document_chars

    def _files(self, user_dir: Path):
        supported = {e.lower() for e in DATA_PREP_CONFIG["supported_extensions"]}

        for directory, _, filenames in os.walk(user_dir):
            for filename in filenames:
                stem, extension = os.path.splitext(filename)

                if extension.lower() not in supported:
                    continue

                path = Path(directory, filename)
                parts = path.relative_to(user_dir).parts

                if len(parts) >= 2:
                    yield path, clean_moodle_name(parts[0]), clean_moodle_name(stem)

    def matches(self, user_id: int | str, query: str) -> list[tuple[Path, str]]:
        """(path, label) of the files whose title the query names, best first."""
        user_dir = self.data_root / str(user_id)
        query_words = _words(query)
        query_keys = _keys(query_words)
        query_phrase = f" {' '.join(query_words)} "
        ranked = []

        for path, course, title in self._files(user_dir):
            title_words = _words(title)
            title_keys = _keys(title_words)
            phrase = len(title_words) >= 2 and f" {' '.join(title_words)} " in query_phrase
            covered = title_keys & query_keys

            # A number alone ("module 2") is no evidence: need two real words of the title.
            names = {key for key in covered if not key.isdigit()}

            if not phrase and (len(names) < 2 or len(covered) / len(title_keys) < MIN_COVERAGE):
                continue

            in_course = bool(_keys(_words(course)) & query_keys)
            score = (phrase, in_course, len(covered) / max(len(title_keys), 1), len(covered))
            ranked.append((score, path))

        ranked.sort(key=lambda item: item[0], reverse=True)

        return [
            (path, path.relative_to(user_dir).as_posix())
            for _, path in ranked[: self.max_documents]
        ]

    def find(self, user_id: int | str, *queries: str) -> list[AttachedDocument]:
        """Documents named in the first query that names any; later queries (earlier
        messages of the conversation) are only tried if the first names none."""
        for query in queries:
            found = self.matches(user_id, query)

            if found:
                return self._load(user_id, found)

        return []

    def _load(self, user_id, found) -> list[AttachedDocument]:
        store = QdrantStore(self.qdrant_client, str(user_id))
        documents = []
        remaining = self.max_chars

        for path, label in found:
            if remaining <= 500:
                break

            text, truncated = store.file_text(
                str(path.resolve()), min(self.per_document_chars, remaining)
            )

            if text:
                documents.append(AttachedDocument(label=label, text=text, truncated=truncated))
                remaining -= len(text)

        return documents

    async def afind(self, user_id, *queries: str) -> list[AttachedDocument]:
        import asyncio

        return await asyncio.to_thread(self.find, user_id, *queries)
