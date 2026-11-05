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

def prepare_file(file_path: Path):
    parser = PARSERS.get(file_path.suffix.lower())

    if parser is None:
        return
    
    documents = []

    try:
        documents = parser(file_path)
        for document in documents:
            document.metadata.update({
                "source": str(file_path)
            })
    except Exception:
        logger.exception(f"Failed to process {file_path}")
    return documents


def batch_preparation(course_dir: Path) -> list[Document]:

    all_documents = []

    for file_path in course_dir.rglob("*"):

        if not file_path.is_file():
            continue

        documents = prepare_file(file_path)

        all_documents.extend(documents)

    return all_documents


if __name__ == "__main__":
    batch_preparation()