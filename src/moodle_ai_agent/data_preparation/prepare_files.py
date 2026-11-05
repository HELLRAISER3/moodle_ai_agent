from moodle_ai_agent.data_preparation.parsers.parse_docx import docx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pptx import pptx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_html import html_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pdf import pdf_to_documents

from moodle_ai_agent.data_preparation.chunking import chunk_documents
from moodle_ai_agent.data_preparation.embeddings import Embeddings
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore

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

def prepare_file(file_path: Path,
                 vector_store: QdrantStore, 
                 embedder: Embeddings,
                ) -> None:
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
    chunks = chunk_documents(documents)
    embeddings = embedder.embed_documents(
        [chunk.page_content for chunk in chunks]
    )
    try:
        vector_store.replace_file_chunks(
            source=str(file_path),
            chunks=chunks,
            embeddings=embeddings,
        )
    except Exception:
        logger.exception(f"Failed to add or replace embeddings into qdrant for {file_path}")

def batch_preparation(course_dir: Path) -> list[Document]:

    if not course_dir.exists():
        logger.warning(f"No course directory exists on {course_dir}")
    for file_path in course_dir.rglob("*"):

        if not file_path.is_file():
            logger.warning(f"No file exists on {file_path}")
            continue
        try:
            prepare_file(file_path)
        except Exception:
            logger.exception(f"Failed to process file: {file_path}")


# Test
# if __name__ == "__main__":
#     sample_test_course_dir = Path("src/moodle_ai_agent/tests/fixtures/test_course_dir")
#     docs = batch_preparation(sample_test_course_dir)
#     chunks = chunk_documents(documents=docs)

#     embedder = Embeddings("cpu")
#     embeddings = embedder.embed_documents(
#         [chunk.page_content for chunk in chunks]
#     ) 

#     vector_store = QdrantStore("001")
#     vector_store.add_batch(
#         chunks=chunks,
#         embeddings=embeddings,
#     )

#     logger.info(f"Preparation finished")
#     logger.info(f"Retrieval test:")

#     query = "Коли виник абсолютизм?"

#     query_embedding = embedder.embed_query(query)
#     results = vector_store.search(
#         query_embedding=query_embedding,
#         limit=5
#     )
#     for rank, (document, score) in enumerate(results, start=1):
#         logger.info(
#             f"\n--- Result {rank} | Score: {score:.4f} ---\n"
#             f"Source: {document.metadata.get('source')}\n"
#             f"Page: {document.metadata.get('page')}\n"
#             f"Text:\n{document.page_content}"
#         )