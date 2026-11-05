from moodle_ai_agent.data_preparation.parsers.parse_docx import docx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pptx import pptx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_html import html_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pdf import pdf_to_documents

from moodle_ai_agent.data_preparation.chunking import chunk_documents

from moodle_ai_agent.logger import logger

from langchain_core.documents import Document

from pathlib import Path


PARSERS = {
    ".docx": docx_to_documents,
    ".pptx": pptx_to_documents,
    ".html": html_to_documents,
    ".htm": html_to_documents,
    ".pdf" : pdf_to_documents,
}

def prepare_file(file_path: Path):
    parser = PARSERS.get(file_path.suffix.lower())

    documents = []

    if parser is None:
        logger.warning(f"The extension of file {file_path} is not supported!")
        return documents
    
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
    if not course_dir.exists():
        logger.warning(f"No course directory exists on {course_dir}")
    for file_path in course_dir.rglob("*"):

        if not file_path.is_file():
            logger.warning(f"No file exists on {file_path}")
            continue

        documents = prepare_file(file_path)

        all_documents.extend(documents)

    return all_documents


if __name__ == "__main__":
    sample_test_course_dir = Path("src/moodle_ai_agent/tests/fixtures/test_course_dir")
    docs = batch_preparation(sample_test_course_dir)
    chunks = chunk_documents(documents=docs)
    logger.info(f"Extracted chunks from {sample_test_course_dir}: {chunks}, length: {len(chunks)}")
    logger.info(f"Chunk example: {chunks[-1]}")
