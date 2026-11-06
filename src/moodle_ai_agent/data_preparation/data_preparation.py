from pathlib import Path

from moodle_ai_agent.data_preparation.parsers.parse_docx import docx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pptx import pptx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_html import html_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pdf import pdf_to_documents

from moodle_ai_agent.data_preparation.chunking import chunk_documents
from moodle_ai_agent.logger import logger


PARSERS = {
    ".docx": docx_to_documents,
    ".pptx": pptx_to_documents,
    ".html": html_to_documents,
    ".htm": html_to_documents,
    ".pdf": pdf_to_documents,
}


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