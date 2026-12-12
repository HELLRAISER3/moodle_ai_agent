import hashlib
import json
from pathlib import Path

from moodle_ai_agent.data_preparation.parsers.parse_docx import docx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pptx import pptx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_html import html_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pdf import pdf_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_txt import txt_to_documents

from moodle_ai_agent.data_preparation.chunking import chunk_documents
from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.utils.names import clean_moodle_name
from moodle_ai_agent.logger import logger

HEADER_MAX_CHARS = 250


PARSERS = {
    ".docx": docx_to_documents,
    ".pptx": pptx_to_documents,
    ".html": html_to_documents,
    ".htm": html_to_documents,
    ".pdf": pdf_to_documents,
    ".txt": txt_to_documents,
}


def context_header(file_path: Path, user_id: str | int) -> str:
    """"Course / section / title" of a file, embedded with every chunk so a
    search like "grading in the Law course" can match the right course even
    when the chunk text itself never names it."""
    root = Path(DATA_INGEST_CONFIG["moodle"]["download_dir"]).resolve() / str(user_id)

    try:
        parts = list(Path(file_path).resolve().relative_to(root).parts)
    except ValueError:
        parts = [Path(file_path).name]

    parts[-1] = Path(parts[-1]).stem
    cleaned = []

    for part in map(clean_moodle_name, parts):
        # Moodle often has a folder named exactly like the file inside it.
        if part and (not cleaned or cleaned[-1] != part):
            cleaned.append(part)

    return " / ".join(cleaned)[:HEADER_MAX_CHARS]


def indexing_signature(model_id: str | None) -> str:
    """Identifies how files are indexed: embedding model plus the rules that
    change what ends up in the index. A file indexed under another signature
    is re-indexed."""
    rules = json.dumps(
        {
            "pdf": DATA_PREP_CONFIG.get("pdf"),
            "chunking": DATA_PREP_CONFIG["chunking"],
            "context_header": HEADER_MAX_CHARS,
        },
        sort_keys=True,
    )

    return f"{model_id}|{hashlib.sha1(rules.encode()).hexdigest()[:8]}"


def parse_and_chunk(file_path: Path):
    parser = PARSERS.get(file_path.suffix.lower())

    if parser is None:
        logger.warning(
            "Unsupported file extension: %s",
            file_path.suffix,
        )
        return None

    documents = parser(file_path)

    for document in documents:
        document.metadata.update({
            "source": str(file_path),
        })

    # Chunk documents
    chunks = chunk_documents(documents)

    return chunks