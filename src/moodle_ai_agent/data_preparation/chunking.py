from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG


def chunk_documents(
    documents: list[Document],
) -> list[Document]:
    """Split extracted Documents into smaller chunks while preserving metadata."""

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=DATA_PREP_CONFIG["chunking"]["chunk_size"],
        chunk_overlap=DATA_PREP_CONFIG["chunking"]["chunk_overlap"],
        separators=[
            "\n\n",
            "\n",
            ". ",
            "? ",
            "! ",
            "; ",
            ", ",
            " ",
            "",
        ],
        add_start_index=True,
    )

    chunks = splitter.split_documents(documents)

    for index, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = index

    return chunks
