from moodle_ai_agent.data_preparation.parsers.parse_docx import docx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pptx import pptx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_html import html_to_documents
from moodle_ai_agent.logger import logger

from langchain_core.documents import Document

from pathlib import Path


PARSERS = {
    ".docx": docx_to_documents,
    ".pptx": pptx_to_documents,
    ".html": html_to_documents,
    ".htm": html_to_documents,
}


def process_course(course_dir: Path, course_id: str) -> list[Document]:

    all_documents = []

    for file_path in course_dir.rglob("*"):

        if not file_path.is_file():
            continue

        parser = PARSERS.get(file_path.suffix.lower())

        if parser is None:
            continue

        try:
            documents = parser(file_path)

            for document in documents:
                document.metadata.update({
                    "course_id": course_id,
                    "source": str(file_path.relative_to(course_dir)),
                })

            all_documents.extend(documents)

        except Exception:
            logger.exception(f"Failed to process {file_path}")

    return all_documents