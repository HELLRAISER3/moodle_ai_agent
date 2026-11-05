from pathlib import Path

import pymupdf  
from langchain_core.documents import Document


def pdf_to_documents(file_path: Path) -> list[Document]:
    """Extract PDF content into page-level LangChain Documents."""

    documents = []

    with pymupdf.open(file_path) as pdf:
        total_pages = len(pdf)

        for page_number, page in enumerate(pdf, start=1):
            text = page.get_text("text", sort=True).strip()

            if not text:
                continue

            documents.append(
                Document(
                    page_content=text,
                    metadata={
                        "source": str(file_path),
                        "file_type": "pdf",
                        "page": page_number,
                        "total_pages": total_pages,
                    },
                )
            )

    return documents
